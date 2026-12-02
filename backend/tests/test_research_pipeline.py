from __future__ import annotations

import math
from datetime import date, timedelta

from agents.dataset import DatasetAgent
from agents.optimizer import OptimizerAgent
from agents.research_supervisor import ResearchSupervisor
from agents.training import TrainingAgent
from agents.walk_forward import WalkForwardAgent
from shared.schemas import MarketBar, StrategyDefinition
from workers.research.sync import CloudSyncClient


def _research_bars(count: int = 220) -> dict[str, list[MarketBar]]:
    start = date(2024, 1, 1)
    bars = []
    for index in range(count):
        close = 100 + index * 0.08 + math.sin(index / 3) * 5
        bars.append(
            MarketBar(
                symbol="AAA",
                market="KR",
                trading_date=start + timedelta(days=index),
                open=close - 0.2,
                high=close + 1.5,
                low=close - 1.5,
                close=close,
                adjusted_close=close,
                volume=100_000 + (index % 20) * 3_000,
            )
        )
    return {"AAA": bars}


def _strategy() -> StrategyDefinition:
    return StrategyDefinition(
        name="research",
        markets=["KR"],
        conditions=[{"type": "rsi_range", "params": {"min": 20, "max": 80}}],
        max_holding_days=5,
    )


def test_outcome_dataset_training_backtest_walk_candidate_flow() -> None:
    bars = _research_bars()
    dataset = DatasetAgent(5).build(bars)
    assert len(dataset.targets) > 100
    assert dataset.quality["duplicates_removed"] == 0
    model = TrainingAgent().train(dataset)
    assert model.dataset_version == dataset.version
    assert model.status in {"VALIDATED", "REJECTED"}
    walk = WalkForwardAgent().run(bars, _strategy(), train_bars=90, test_bars=30)
    assert walk.windows
    assert all(window.train_end < window.test_start for window in walk.windows)
    optimized = OptimizerAgent().optimize(
        bars,
        _strategy(),
        stop_losses=(0.03,),
        take_profits=(0.06,),
        holding_periods=(5,),
    )
    assert len(optimized) == 1
    decision = ResearchSupervisor(min_trades=1).decide(
        {"1M": optimized[0].result, "6M": optimized[0].result},
        walk_forward_score=walk.score,
        cost_stress_returns={0.001: 0.01},
    )
    assert decision.status in {"PAPER_CANDIDATE", "REJECTED"}


def test_training_failure_does_not_create_an_active_model() -> None:
    tiny = _research_bars(25)
    model = TrainingAgent().train(DatasetAgent(5).build(tiny))
    assert model.status == "REJECTED"


def test_cloud_disconnect_queues_payload(db_session) -> None:
    client = CloudSyncClient(db_session, "", "")
    before = len(client._cursor("research-results").pending_payloads)
    result = client.upload("research-results", [{"status": "PAPER_CANDIDATE", "score": 0.2}])
    assert result.status == "QUEUED_RETRY"
    assert result.queued == before + 1
