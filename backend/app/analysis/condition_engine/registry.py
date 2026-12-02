from __future__ import annotations

from app.analysis.condition_engine.advanced_conditions import (
    BoxBreakoutStrategy,
    GapHoldStrategy,
    LongBottomBreakoutStrategy,
    MovingAverageAlignmentStartStrategy,
    OversoldReboundStrategy,
    PeriodBreakoutStrategy,
    PullbackStrategy,
    VolatilitySqueezeBreakoutStrategy,
    VolumePullbackStrategy,
)
from app.analysis.condition_engine.base import ConditionStrategy, FieldComparisonStrategy, Snapshot
from app.analysis.condition_engine.fundamental_conditions import FundamentalFieldStrategy
from app.analysis.condition_engine.moving_average_conditions import (
    CloseVsMovingAverageStrategy,
    MovingAverageAlignmentStrategy,
    MovingAverageCrossStrategy,
)
from app.analysis.condition_engine.price_conditions import ChangePctStrategy, PriceStrategy
from app.analysis.condition_engine.technical_conditions import RsiRangeStrategy
from app.analysis.condition_engine.volume_conditions import (
    TradingValueStrategy,
    VolumeRatioStrategy,
    VolumeStrategy,
    VolumeSurgeStrategy,
)
from app.core.exceptions import AppError
from app.domain.schemas.screener import ConditionDefinition, ConditionGroup, ConditionType


class ConditionRegistry:
    def __init__(self) -> None:
        self._strategies: dict[ConditionType, ConditionStrategy] = {}

    def register(self, condition_type: ConditionType, strategy: ConditionStrategy) -> None:
        self._strategies[condition_type] = strategy

    def evaluate(self, snapshot: Snapshot, definition: ConditionDefinition) -> bool:
        strategy = self._strategies.get(definition.type)
        if strategy is None:
            raise AppError(
                "INVALID_SCREENER_CONDITION", f"아직 지원하지 않는 조건입니다: {definition.type}"
            )
        return strategy.evaluate(snapshot, definition.params)

    def evaluate_group(self, snapshot: Snapshot, group: ConditionGroup) -> bool:
        values = [self.evaluate(snapshot, item) for item in group.conditions]
        values.extend(self.evaluate_group(snapshot, child) for child in group.groups)
        if not values:
            return True
        return all(values) if group.logic == "AND" else any(values)


def build_registry() -> ConditionRegistry:
    registry = ConditionRegistry()
    registry.register(ConditionType.MA_CROSS, MovingAverageCrossStrategy())
    registry.register(ConditionType.CLOSE_VS_MA, CloseVsMovingAverageStrategy())
    registry.register(ConditionType.MA_ALIGNMENT, MovingAverageAlignmentStrategy())
    registry.register(ConditionType.PRICE, PriceStrategy())
    registry.register(ConditionType.CHANGE_PCT, ChangePctStrategy())
    registry.register(ConditionType.VOLUME, VolumeStrategy())
    registry.register(ConditionType.TRADING_VALUE, TradingValueStrategy())
    registry.register(ConditionType.VOLUME_RATIO, VolumeRatioStrategy())
    registry.register(ConditionType.VOLUME_SURGE, VolumeSurgeStrategy())
    registry.register(ConditionType.RSI_RANGE, RsiRangeStrategy())
    registry.register(ConditionType.PULLBACK, PullbackStrategy())
    registry.register(ConditionType.BOX_BREAKOUT, BoxBreakoutStrategy())
    registry.register(ConditionType.PERIOD_BREAKOUT, PeriodBreakoutStrategy())
    registry.register(ConditionType.OVERSOLD_REBOUND, OversoldReboundStrategy())
    registry.register(ConditionType.MA_ALIGNMENT_START, MovingAverageAlignmentStartStrategy())
    registry.register(
        ConditionType.VOLATILITY_SQUEEZE_BREAKOUT, VolatilitySqueezeBreakoutStrategy()
    )
    registry.register(ConditionType.LONG_BOTTOM_BREAKOUT, LongBottomBreakoutStrategy())
    registry.register(ConditionType.VOLUME_PULLBACK, VolumePullbackStrategy())
    registry.register(ConditionType.GAP_HOLD, GapHoldStrategy())
    registry.register(ConditionType.IS_HALTED, FieldComparisonStrategy("is_halted"))
    registry.register(ConditionType.MARKET_CAP, FundamentalFieldStrategy("market_cap"))
    registry.register(ConditionType.NAME, FieldComparisonStrategy("name"))
    registry.register(ConditionType.SYMBOL, FieldComparisonStrategy("symbol"))
    registry.register(ConditionType.EXCHANGE, FieldComparisonStrategy("exchange"))
    registry.register(ConditionType.SECTOR, FieldComparisonStrategy("sector"))
    registry.register(ConditionType.THEME, FieldComparisonStrategy("theme"))
    registry.register(ConditionType.INSTRUMENT_TYPE, FieldComparisonStrategy("instrument_type"))
    for condition_type in (
        ConditionType.PER,
        ConditionType.PBR,
        ConditionType.ROE,
        ConditionType.REVENUE_GROWTH,
        ConditionType.OPERATING_MARGIN,
        ConditionType.DEBT_RATIO,
        ConditionType.DIVIDEND_YIELD,
    ):
        registry.register(condition_type, FundamentalFieldStrategy(condition_type.value))
    return registry
