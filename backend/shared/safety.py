from __future__ import annotations

from dataclasses import dataclass
from typing import NoReturn

LIVE_TRADING_BLOCK_CODE = "LIVE_TRADING_PERMANENTLY_BLOCKED"


class LiveTradingBlocked(PermissionError):
    code = LIVE_TRADING_BLOCK_CODE


def block_live_trading(action: str = "live order") -> NoReturn:
    raise LiveTradingBlocked(f"{action}: 실거래는 모든 Runtime에서 영구 차단되어 있습니다")


@dataclass(frozen=True, slots=True)
class DisabledLiveBrokerAdapter:
    """Non-configurable tombstone replacing every possible live broker adapter."""

    enabled: bool = False
    name: str = "DISABLED_LIVE_BROKER"

    def submit_order(self, *_: object, **__: object) -> NoReturn:
        block_live_trading("broker live order")

    def cancel_order(self, *_: object, **__: object) -> NoReturn:
        block_live_trading("broker live cancel")


LIVE_BROKER = DisabledLiveBrokerAdapter()


def live_trading_enabled() -> bool:
    """This constant result cannot be changed by an environment variable or frontend."""
    return False

