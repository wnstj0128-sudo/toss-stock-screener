from datetime import UTC, datetime

from sqlalchemy import select

from app.infrastructure.database.models import AgentEvent, PaperPosition, PaperTradeOutcome
from shared.repositories.paper_ledger import PaperLedger
from shared.schemas import MarketQuote, OrderSide, PaperOrderRequest


def _request(account_id: int, side: OrderSide, key: str, price: float,
             quantity: float = 1) -> PaperOrderRequest:
    return PaperOrderRequest(
        account_id=account_id, account_type="CHAMPION", market="KR", symbol="V2SELL",
        side=side, quantity=quantity,
        quote=MarketQuote(market="KR", symbol="V2SELL", price=price,
                          observed_at=datetime.now(UTC)),
        idempotency_key=key, reason="TAKE_PROFIT" if side == OrderSide.SELL else "TEST_ENTRY",
        trade_id="trade-v2-sell", decision_id="decision-v2-sell",
        matched_conditions=[{"type": "price", "matched": True}],
        entry_reason="WHY_BOUGHT_TEST", session="REGULAR",
    )


def test_paper_sell_closes_position_saves_outcome_and_lineage(db_session) -> None:
    ledger = PaperLedger(db_session)
    account = ledger.ensure_account("CHAMPION")
    ledger.submit(_request(account.id, OrderSide.BUY, "v2-sell-buy-0001", 100))
    position = db_session.scalar(select(PaperPosition).where(PaperPosition.symbol == "V2SELL"))
    assert position and position.status == "OPEN"
    ledger.submit(_request(account.id, OrderSide.SELL, "v2-sell-out-0001", 110))
    db_session.flush()
    assert position.status == "CLOSED"
    outcome = db_session.scalar(select(PaperTradeOutcome).where(
        PaperTradeOutcome.trade_id == "trade-v2-sell"))
    assert outcome is not None
    assert outcome.exit_price > 0 and outcome.holding_seconds >= 0
    types = list(db_session.scalars(select(AgentEvent.event_type).where(
        AgentEvent.trade_id == "trade-v2-sell")).all())
    assert "PAPER_SELL" in types
    assert "POSITION_CLOSED" in types
    assert "OUTCOME_SAVED" in types


def test_champion_and_exploration_accounts_are_separate(db_session) -> None:
    champion, exploration = PaperLedger(db_session).ensure_accounts()
    assert champion.id != exploration.id
    assert champion.account_type == "CHAMPION"
    assert exploration.account_type == "EXPLORATION"
    assert exploration.initial_cash < champion.initial_cash
