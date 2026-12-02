from __future__ import annotations

US_KOREAN_NAMES = {
    "AAPL": "애플",
    "MSFT": "마이크로소프트",
    "NVDA": "엔비디아",
    "AMZN": "아마존",
    "GOOGL": "알파벳",
    "GOOG": "알파벳",
    "META": "메타 플랫폼스",
    "TSLA": "테슬라",
    "AVGO": "브로드컴",
    "AMD": "AMD",
    "NFLX": "넷플릭스",
    "ORCL": "오라클",
    "CRM": "세일즈포스",
    "INTC": "인텔",
    "QCOM": "퀄컴",
    "PLTR": "팔란티어",
    "COIN": "코인베이스",
    "MSTR": "스트래티지",
    "JPM": "JP모건 체이스",
    "V": "비자",
    "MA": "마스터카드",
    "WMT": "월마트",
    "COST": "코스트코",
    "KO": "코카콜라",
    "PEP": "펩시코",
    "DIS": "월트 디즈니",
    "BA": "보잉",
    "NKE": "나이키",
    "LLY": "일라이 릴리",
    "UNH": "유나이티드헬스 그룹",
    "XOM": "엑슨 모빌",
    "CVX": "셰브론",
    "SPY": "SPDR S&P 500 ETF",
    "QQQ": "인베스코 QQQ",
}


def display_name(market: str | None, symbol: str | None, name: str | None) -> str:
    """Prefer a Korean-facing label while retaining the persisted official fallback."""
    normalized_symbol = (symbol or "").upper()
    if market == "US":
        alias = US_KOREAN_NAMES.get(normalized_symbol)
        if alias:
            return alias
    return name or symbol or "종목명 미확인"
