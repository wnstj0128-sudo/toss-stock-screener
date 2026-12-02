from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.core.exceptions import AppError
from app.domain.schemas.screener import ComparisonOperator

Snapshot = dict[str, Any]


def compare(actual: Any, operator: str, expected: Any, maximum: Any = None) -> bool:
    try:
        op = ComparisonOperator(operator)
    except ValueError as exc:
        raise AppError("INVALID_SCREENER_CONDITION", f"지원하지 않는 연산자: {operator}") from exc
    if actual is None:
        return False
    if op == ComparisonOperator.EQ:
        return bool(actual == expected)
    if op == ComparisonOperator.NE:
        return bool(actual != expected)
    if op == ComparisonOperator.GT:
        return bool(actual > expected)
    if op == ComparisonOperator.GTE:
        return bool(actual >= expected)
    if op == ComparisonOperator.LT:
        return bool(actual < expected)
    if op == ComparisonOperator.LTE:
        return bool(actual <= expected)
    if op == ComparisonOperator.BETWEEN:
        return bool(expected <= actual <= maximum)
    if op == ComparisonOperator.CONTAINS:
        return str(expected).casefold() in str(actual).casefold()
    return False


class ConditionStrategy(ABC):
    @abstractmethod
    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool: ...


class FieldComparisonStrategy(ConditionStrategy):
    def __init__(self, field: str):
        self.field = field

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> bool:
        return compare(
            snapshot.get(self.field),
            str(params.get("operator", "==")),
            params.get("value"),
            params.get("max"),
        )
