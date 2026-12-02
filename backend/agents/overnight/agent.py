from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import fmean, pstdev

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import DailyBar, Instrument, MarketCandidate


@dataclass(frozen=True, slots=True)
class OvernightCandidate:
    market: str
    symbol: str
    candidate_type: str
    rebound_score: float
    momentum_score: float
    liquidity_score: float
    risk_score: float
    final_score: float
    features: dict[str, float]


class OvernightCandidateAgent:
    name = "OVERNIGHT_CANDIDATE_AGENT"

    def score(self, market: str, symbol: str, closes: list[float], volumes: list[float]) -> OvernightCandidate | None:
        if len(closes) < 20 or len(volumes) < 20 or min(closes) <= 0:
            return None
        ret5 = closes[-1] / closes[-6] - 1
        ret20 = closes[-1] / closes[-20] - 1
        drawdown = closes[-1] / max(closes[-20:]) - 1
        daily = [closes[i] / closes[i - 1] - 1 for i in range(len(closes) - 19, len(closes))]
        volatility = pstdev(daily) if len(daily) > 1 else 0.0
        volume_ratio = volumes[-1] / max(fmean(volumes[-20:]), 1.0)
        rebound = max(0.0, min(1.0, (-drawdown * 6) + max(ret5, 0) * 4))
        momentum = max(0.0, min(1.0, ret5 * 5 + ret20 * 2 + 0.5))
        liquidity = max(0.0, min(1.0, volume_ratio / 2))
        risk = max(0.0, min(1.0, 1 - volatility * 12))
        candidate_type = "REBOUND" if rebound >= momentum else "MOMENTUM_CONTINUATION"
        final = 0.35 * rebound + 0.35 * momentum + 0.2 * liquidity + 0.1 * risk
        return OvernightCandidate(market, symbol, candidate_type, rebound, momentum,
                                  liquidity, risk, final,
                                  {"return_5d": ret5, "return_20d": ret20,
                                   "drawdown_20d": drawdown, "volatility_20d": volatility,
                                   "volume_ratio_20d": volume_ratio})

    def run(
        self,
        db: Session,
        *,
        candidate_date: date,
        top_n: int = 20,
        market: str | None = None,
        data_through: date | None = None,
        symbols: list[str] | None = None,
        data_environment: str = "REAL_MARKET",
    ) -> list[MarketCandidate]:
        ranked: list[OvernightCandidate] = []
        instrument_query = select(Instrument).where(Instrument.is_active.is_(True))
        if market:
            instrument_query = instrument_query.where(Instrument.market == market)
        if symbols is not None:
            instrument_query = instrument_query.where(Instrument.symbol.in_(symbols))
        cutoff = data_through or candidate_date
        for instrument in db.scalars(instrument_query).all():
            bars = list(db.scalars(select(DailyBar).where(
                DailyBar.instrument_id == instrument.id, DailyBar.trading_date <= cutoff
            ).order_by(DailyBar.trading_date.desc()).limit(30)).all())
            bars.reverse()
            candidate = self.score(instrument.market, instrument.symbol,
                                   [bar.close for bar in bars], [bar.volume for bar in bars])
            if candidate:
                ranked.append(candidate)
        ranked.sort(key=lambda item: item.final_score, reverse=True)
        cleanup = delete(MarketCandidate).where(
            MarketCandidate.candidate_date == candidate_date,
            MarketCandidate.stage == "OVERNIGHT",
        )
        if market:
            cleanup = cleanup.where(MarketCandidate.market == market)
        db.execute(cleanup)
        db.flush()
        rows: list[MarketCandidate] = []
        for rank, item in enumerate(ranked[:top_n], start=1):
            row = MarketCandidate(candidate_date=candidate_date, market=item.market,
                symbol=item.symbol, stage="OVERNIGHT", candidate_type=item.candidate_type)
            row.rebound_score = item.rebound_score
            row.momentum_score = item.momentum_score
            row.liquidity_score = item.liquidity_score
            row.risk_score = item.risk_score
            row.final_score = item.final_score
            row.candidate_score = item.final_score
            row.rank = rank
            row.market_regime = (
                "UPTREND" if item.features["return_20d"] > 0.03
                else "DOWNTREND" if item.features["return_20d"] < -0.03
                else "SIDEWAYS"
            )
            row.matched_conditions = [
                {"type": "candidate_type", "value": item.candidate_type},
                {"type": "liquidity_score", "value": item.liquidity_score},
            ]
            row.data_environment = data_environment
            row.features_json = item.features
            db.add(row)
            rows.append(row)
        db.flush()
        return rows
