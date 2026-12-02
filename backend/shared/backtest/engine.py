from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, time
from statistics import mean, pstdev

from shared.execution import CostModel, PaperExecutionEngine
from shared.features import FeatureEngine
from shared.risk import PortfolioState, RiskEngine, RiskLimits
from shared.schemas import MarketBar, MarketQuote, OrderSide, PaperOrderRequest, StrategyDefinition
from shared.strategy_engine import StrategyEvaluator


@dataclass(slots=True)
class _Position:
    symbol: str
    market: str
    quantity: float
    entry_price: float
    entry_market_price: float
    entry_at: datetime
    signal_date: object
    entry_fee: float
    entry_slippage: float
    highest_price: float
    lowest_price: float
    holding_days: int = 0


@dataclass(frozen=True, slots=True)
class BacktestTradeResult:
    symbol: str
    market: str
    signal_date: object
    entry_date: object
    exit_date: object
    quantity: float
    entry_price: float
    exit_price: float
    gross_return: float
    net_return: float
    pnl: float
    fees: float
    tax: float
    slippage: float
    mae: float
    mfe: float
    exit_reason: str


@dataclass(frozen=True, slots=True)
class DailyNavPoint:
    date: object
    cash: float
    market_value: float
    nav: float
    exposure: float


@dataclass(frozen=True, slots=True)
class BacktestMetrics:
    total_return: float
    cagr: float
    mdd: float
    win_rate: float
    profit_factor: float
    average_win: float
    average_loss: float
    expectancy: float
    trade_count: int
    exposure: float
    turnover: float
    total_cost: float
    mae: float
    mfe: float
    sharpe: float
    sortino: float


@dataclass(frozen=True, slots=True)
class BacktestResult:
    metrics: BacktestMetrics
    trades: tuple[BacktestTradeResult, ...]
    daily_nav: tuple[DailyNavPoint, ...]
    status: str
    anomaly_reasons: tuple[str, ...]
    assumptions: dict[str, object]
    skipped: dict[str, int]


class BacktestAnomalyDetector:
    def detect(
        self,
        metrics: BacktestMetrics,
        trades: Iterable[BacktestTradeResult],
        nav: Iterable[DailyNavPoint],
        *,
        max_exposure: float,
    ) -> tuple[str, ...]:
        reasons: list[str] = []
        if not math.isfinite(metrics.total_return) or metrics.total_return > 10 or metrics.total_return < -1:
            reasons.append("ABNORMAL_TOTAL_RETURN")
        if not math.isfinite(metrics.cagr) or metrics.cagr > 5:
            reasons.append("ABNORMAL_CAGR")
        if metrics.trade_count >= 5 and metrics.profit_factor > 20:
            reasons.append("ABNORMAL_PROFIT_FACTOR")
        if any(abs(item.net_return) > 2 for item in trades):
            reasons.append("ABNORMAL_TRADE_PNL")
        if any(not math.isfinite(item.nav) or item.nav <= 0 for item in nav):
            reasons.append("INVALID_NAV")
        if any(item.exposure > max_exposure + 1e-8 for item in nav):
            reasons.append("EXPOSURE_LIMIT_BREACH")
        return tuple(reasons)


class BacktestEngine:
    engine_version = "futureco-event-backtest-v1"

    def __init__(
        self,
        *,
        initial_cash: float = 100_000_000.0,
        costs: CostModel | None = None,
        risk_limits: RiskLimits | None = None,
    ) -> None:
        self.initial_cash = initial_cash
        self.execution = PaperExecutionEngine(costs)
        self.costs = self.execution.costs
        self.risk_limits = risk_limits or RiskLimits(max_quote_age_seconds=86_400)
        self.risk = RiskEngine(self.risk_limits)
        self.features = FeatureEngine()
        self.strategy = StrategyEvaluator()
        self.anomalies = BacktestAnomalyDetector()

    def run(
        self,
        bars_by_symbol: Mapping[str, Iterable[MarketBar]],
        strategy: StrategyDefinition,
    ) -> BacktestResult:
        series = {
            symbol: sorted((bar for bar in bars if bar.is_final), key=lambda item: item.trading_date)
            for symbol, bars in bars_by_symbol.items()
        }
        dates = sorted({bar.trading_date for bars in series.values() for bar in bars})
        by_symbol_date = {
            symbol: {bar.trading_date: bar for bar in bars} for symbol, bars in series.items()
        }
        histories: dict[str, list[MarketBar]] = {symbol: [] for symbol in series}
        positions: dict[str, _Position] = {}
        pending: dict[str, object] = {}
        cash = self.initial_cash
        trades: list[BacktestTradeResult] = []
        nav_points: list[DailyNavPoint] = []
        skipped = {
            "duplicate_signal": 0,
            "duplicate_entry": 0,
            "risk": 0,
            "capacity": 0,
            "no_next_bar": 0,
        }
        total_turnover = 0.0
        latest_prices: dict[str, float] = {}

        for current_date in dates:
            day_bars = {
                symbol: bars[current_date]
                for symbol, bars in by_symbol_date.items()
                if current_date in bars
            }
            for symbol, bar in day_bars.items():
                latest_prices[symbol] = bar.close
                histories[symbol].append(bar)

            # Signals confirmed on D are executed only at D+1 open.
            for symbol in list(pending):
                bar = day_bars.get(symbol)
                if bar is None:
                    continue
                if symbol in positions:
                    skipped["duplicate_entry"] += 1
                    pending.pop(symbol, None)
                    continue
                nav_before = cash + sum(
                    position.quantity * latest_prices.get(key, position.entry_price)
                    for key, position in positions.items()
                )
                requested_amount = min(
                    nav_before * min(strategy.position_weight, self.risk_limits.max_position_weight),
                    self.risk_limits.max_order_amount,
                    cash,
                )
                unit_cash_cost = (
                    bar.open
                    * (1 + self.costs.slippage_rate)
                    * (1 + self.costs.fee_rate)
                )
                quantity = math.floor(requested_amount / unit_cash_cost)
                if quantity <= 0:
                    skipped["capacity"] += 1
                    pending.pop(symbol, None)
                    continue
                at = datetime.combine(current_date, time(9), tzinfo=UTC)
                quote = MarketQuote(
                    symbol=symbol,
                    market=bar.market,
                    price=bar.open,
                    observed_at=at,
                    source="historical_next_open",
                )
                request = PaperOrderRequest(
                    account_id=1,
                    symbol=symbol,
                    market=bar.market,
                    side=OrderSide.BUY,
                    quantity=quantity,
                    quote=quote,
                    idempotency_key=f"bt:{strategy.definition_hash}:{symbol}:{current_date}:BUY",
                )
                invested = sum(
                    position.quantity * latest_prices.get(key, position.entry_price)
                    for key, position in positions.items()
                )
                portfolio = PortfolioState(
                    equity=nav_before,
                    cash=cash,
                    invested_amount=invested,
                    open_symbols=set(positions),
                    daily_orders=0,
                )
                decision = self.risk.evaluate(request, portfolio, now=at)
                if not decision.allowed:
                    skipped["risk"] += 1
                    pending.pop(symbol, None)
                    continue
                fill = self.execution.execute(request, at=at)
                cash += fill.net_cash_change
                total_turnover += fill.gross_amount
                positions[symbol] = _Position(
                    symbol=symbol,
                    market=bar.market,
                    quantity=quantity,
                    entry_price=fill.fill_price,
                    entry_market_price=bar.open,
                    entry_at=at,
                    signal_date=pending[symbol],
                    entry_fee=fill.fee,
                    entry_slippage=fill.slippage,
                    highest_price=max(fill.fill_price, bar.high),
                    lowest_price=min(fill.fill_price, bar.low),
                )
                pending.pop(symbol, None)

            for symbol, position in list(positions.items()):
                bar = day_bars.get(symbol)
                if bar is None:
                    continue
                position.highest_price = max(position.highest_price, bar.high)
                position.lowest_price = min(position.lowest_price, bar.low)
                if current_date > position.entry_at.date():
                    position.holding_days += 1
                exit_price, reason = self._exit_price(position, bar, strategy)
                if exit_price is None:
                    continue
                at = datetime.combine(current_date, time(15, 30), tzinfo=UTC)
                quote = MarketQuote(
                    symbol=symbol,
                    market=bar.market,
                    price=exit_price,
                    observed_at=at,
                    source="historical_exit",
                )
                request = PaperOrderRequest(
                    account_id=1,
                    symbol=symbol,
                    market=bar.market,
                    side=OrderSide.SELL,
                    quantity=position.quantity,
                    quote=quote,
                    idempotency_key=f"bt:{strategy.definition_hash}:{symbol}:{current_date}:SELL",
                    reason=reason,
                )
                fill = self.execution.execute(request, at=at)
                cash += fill.net_cash_change
                total_turnover += fill.gross_amount
                gross_return = fill.fill_price / position.entry_price - 1
                all_fees = position.entry_fee + fill.fee
                all_slippage = position.entry_slippage + fill.slippage
                pnl = (
                    (fill.fill_price - position.entry_price) * position.quantity
                    - all_fees
                    - fill.tax
                )
                invested = position.entry_price * position.quantity
                trades.append(
                    BacktestTradeResult(
                        symbol=symbol,
                        market=bar.market,
                        signal_date=position.signal_date,
                        entry_date=position.entry_at.date(),
                        exit_date=current_date,
                        quantity=position.quantity,
                        entry_price=position.entry_price,
                        exit_price=fill.fill_price,
                        gross_return=gross_return,
                        net_return=pnl / invested if invested else 0.0,
                        pnl=pnl,
                        fees=all_fees,
                        tax=fill.tax,
                        slippage=all_slippage,
                        mae=position.lowest_price / position.entry_price - 1,
                        mfe=position.highest_price / position.entry_price - 1,
                        exit_reason=reason,
                    )
                )
                del positions[symbol]

            # End-of-day scanner/strategy evaluation; no same-close fill.
            for symbol in day_bars:
                if symbol in positions:
                    continue
                snapshot = self.features.build_snapshot(histories[symbol])
                if snapshot is None:
                    continue
                if self.strategy.evaluate_entry(snapshot, strategy).value == "BUY":
                    if symbol in pending:
                        skipped["duplicate_signal"] += 1
                    else:
                        pending[symbol] = current_date

            market_value = sum(
                position.quantity * latest_prices.get(symbol, position.entry_price)
                for symbol, position in positions.items()
            )
            nav = cash + market_value
            nav_points.append(
                DailyNavPoint(
                    date=current_date,
                    cash=cash,
                    market_value=market_value,
                    nav=nav,
                    exposure=market_value / nav if nav > 0 else math.inf,
                )
            )

        skipped["no_next_bar"] += len(pending)
        metrics = self._metrics(trades, nav_points, total_turnover)
        anomaly_reasons = self.anomalies.detect(
            metrics, trades, nav_points, max_exposure=self.risk_limits.max_invested_weight
        )
        return BacktestResult(
            metrics=metrics,
            trades=tuple(trades),
            daily_nav=tuple(nav_points),
            status="BACKTEST_REQUIRES_AUDIT" if anomaly_reasons else "COMPLETED",
            anomaly_reasons=anomaly_reasons,
            assumptions={
                "signal": "DAILY_CLOSE_FINAL",
                "entry": "NEXT_OPEN",
                "same_bar_stop_take": "WORST_CASE_STOP_FIRST",
                "mark_to_market_nav": True,
                "fee_rate": self.costs.fee_rate,
                "kr_sell_tax_rate": self.costs.kr_sell_tax_rate,
                "us_sell_tax_rate": self.costs.us_sell_tax_rate,
                "slippage_rate": self.costs.slippage_rate,
                "adjusted_close_features": True,
                "survivorship_bias": "SOURCE_DATA_DEPENDENT",
                "corporate_actions": "ADJUSTED_CLOSE_FEATURES_RAW_OHLC_EXECUTION",
                "fx": "NOT_CONVERTED_SINGLE_BASE_CURRENCY",
            },
            skipped=skipped,
        )

    @staticmethod
    def _exit_price(
        position: _Position, bar: MarketBar, strategy: StrategyDefinition
    ) -> tuple[float | None, str]:
        stop = position.entry_price * (1 - strategy.stop_loss_pct)
        take = position.entry_price * (1 + strategy.take_profit_pct)
        if bar.open <= stop:
            return bar.open, "STOP_GAP"
        if bar.open >= take:
            return bar.open, "TAKE_GAP"
        stop_hit = bar.low <= stop
        take_hit = bar.high >= take
        if stop_hit:
            return stop, "STOP_LOSS" if not take_hit else "STOP_AND_TAKE_WORST_CASE"
        if take_hit:
            return take, "TAKE_PROFIT"
        if position.holding_days >= strategy.max_holding_days:
            return bar.close, "TIME_EXIT"
        return None, ""

    def _metrics(
        self,
        trades: list[BacktestTradeResult],
        nav: list[DailyNavPoint],
        turnover_amount: float,
    ) -> BacktestMetrics:
        final_nav = nav[-1].nav if nav else self.initial_cash
        total_return = final_nav / self.initial_cash - 1
        days = max(1, (nav[-1].date - nav[0].date).days) if len(nav) > 1 else 1
        cagr = (final_nav / self.initial_cash) ** (365 / days) - 1 if final_nav > 0 else -1.0
        peak = self.initial_cash
        mdd = 0.0
        daily_returns: list[float] = []
        previous_nav = self.initial_cash
        for point in nav:
            peak = max(peak, point.nav)
            mdd = min(mdd, point.nav / peak - 1)
            daily_returns.append(point.nav / previous_nav - 1)
            previous_nav = point.nav
        wins = [item.pnl for item in trades if item.pnl > 0]
        losses = [item.pnl for item in trades if item.pnl < 0]
        gross_profit, gross_loss = sum(wins), abs(sum(losses))
        profit_factor = gross_profit / gross_loss if gross_loss else (math.inf if gross_profit else 0.0)
        average_win = mean(wins) if wins else 0.0
        average_loss = mean(losses) if losses else 0.0
        expectancy = mean([item.pnl for item in trades]) if trades else 0.0
        std = pstdev(daily_returns) if len(daily_returns) > 1 else 0.0
        downside = [value for value in daily_returns if value < 0]
        downside_std = pstdev(downside) if len(downside) > 1 else 0.0
        daily_mean = mean(daily_returns) if daily_returns else 0.0
        return BacktestMetrics(
            total_return=total_return,
            cagr=cagr,
            mdd=mdd,
            win_rate=len(wins) / len(trades) if trades else 0.0,
            profit_factor=profit_factor,
            average_win=average_win,
            average_loss=average_loss,
            expectancy=expectancy,
            trade_count=len(trades),
            exposure=mean([point.exposure for point in nav]) if nav else 0.0,
            turnover=turnover_amount / self.initial_cash,
            total_cost=sum(item.fees + item.tax + item.slippage for item in trades),
            mae=mean([item.mae for item in trades]) if trades else 0.0,
            mfe=mean([item.mfe for item in trades]) if trades else 0.0,
            sharpe=(daily_mean / std) * math.sqrt(252) if std else 0.0,
            sortino=(daily_mean / downside_std) * math.sqrt(252) if downside_std else 0.0,
        )
