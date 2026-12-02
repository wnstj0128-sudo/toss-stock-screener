# 데이터베이스

SQLite 기본 파일은 `backend/data/stock_screener.db`다. SQLAlchemy 2.x 선언형 모델을 사용한다.

| 테이블 | 역할 | 핵심 제약 |
|---|---|---|
| `instruments` | KR/US 종목 마스터와 mock 재무값 | UNIQUE(market, symbol) |
| `daily_bars` | OHLCV·거래대금·마감 여부 | UNIQUE(instrument_id, trading_date) |
| `technical_indicators` | MA, 거래량 MA, RSI, MACD, Bollinger | UNIQUE(instrument_id, trading_date) |
| `technical_signals` | 계산된 MA 교차 신호 | instrument/date 인덱스 |
| `saved_screeners` | 조건 JSON, 정렬, 즐겨찾기, 템플릿 | id PK |
| `screener_runs` | 요청 스냅샷과 실행 시각/건수 | saved_screener nullable FK |
| `screener_run_items` | 실행 당시 종목 결과 스냅샷 | run_id FK |
| `watchlists` | 관심목록 | id PK |
| `watchlist_items` | 관심 종목 | UNIQUE(watchlist_id, instrument_id) |
| `app_settings` | 로컬 설정 JSON | key PK |

금액/가격은 MVP mock 계산 편의를 위해 SQLite `FLOAT`다. 실거래 또는 회계 정밀도가 필요한 단계에서는 통화별 스케일을 정하고 `DECIMAL` 또는 정수 최소단위로 마이그레이션한다.

Seed는 개발 데이터를 전부 재생성하므로 로컬 환경에서만 실행한다. 40종목, 종목당 150영업일, 기본 템플릿 7개를 만든다.
