from sqlalchemy import select

from app.infrastructure.database.models import StrategyRecord
from shared.repositories.registries import StrategyRegistryService
from shared.schemas import StrategyDefinition
from workers.paper import PaperTradingWorker


def test_challenger_is_an_exploration_paper_strategy(db_session) -> None:
    strategy = StrategyRegistryService(db_session).create(
        "v2-exploration-worker",
        StrategyDefinition(name="exploration", markets=["KR"], conditions=[]),
        status="PAPER_CANDIDATE",
    )
    strategy.role = "CHALLENGER"
    db_session.flush()
    worker = PaperTradingWorker(db_session, "STANDALONE_LOCAL")
    challenger = db_session.scalar(select(StrategyRecord).where(
        StrategyRecord.id == strategy.id,
        StrategyRecord.role.in_(["CHALLENGER", "EXPLORATION"]),
        StrategyRecord.status.in_(["PAPER_CANDIDATE", "PAPER_CHALLENGER"]),
    ))
    assert challenger is not None
    assert worker.ledger.ensure_account("EXPLORATION").initial_cash == 10_000_000
