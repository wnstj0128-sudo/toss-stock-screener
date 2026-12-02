from app.analysis.condition_engine.base import FieldComparisonStrategy


class PriceStrategy(FieldComparisonStrategy):
    def __init__(self) -> None:
        super().__init__("current_price")


class ChangePctStrategy(FieldComparisonStrategy):
    def __init__(self) -> None:
        super().__init__("change_pct")
