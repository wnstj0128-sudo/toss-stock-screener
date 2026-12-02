# FutureCo Stock V2 구현 보고서

작성 기준: 2026-08-12 (Asia/Seoul)

## 2026-08-19 운영 점검 보완

- V2 사이트를 기존 운영 시세 DB에 비파괴적으로 연결하고 적용 전 SQLite 온라인 백업을 생성했다.
- Toss 운영 실시간 시세 캐시를 PAPER 체결·포지션 평가에 연결했다. 실제 증권사 주문은 계속 영구 차단된다.
- 검증된 운영 전략 1개를 `PAPER_ACTIVE / CHAMPION`으로 자동 복원하며 PAPER 워커를 항상 실행한다.
- 워커 검색 범위를 실시간 감시 종목으로 제한해 전체 1만5천 종목 로딩에 따른 API 정지를 제거했다.
- 기존 `web_paper_orders`와 `web_paper_positions`를 V2 라이브 화면에 병합해 재접속 후에도 거래내역이 유지된다.
- UI를 흰색·회색 기본 배경과 파란색 동작 강조색으로 변경했다.

## A. 현재 시스템 Audit

V1의 조건검색, 저장 조건식, 공통 전략 평가기, 이벤트 기반 백테스트, Walk-Forward,
PAPER 체결/리스크, Outcome, 세 Runtime Profile, 실거래 영구 차단을 보존했다.

| 영역 | V2 최종 상태 | 근거 |
|---|---|---|
| Market Collector | BLOCKED_BY_EXTERNAL_DEPENDENCY | Toss 공식 인증·endpoint·응답 필드 문서가 제공되지 않아 adapter가 의도적으로 501을 반환한다. Mock/local DB 수집 경계는 동작한다. |
| Market Agent | IMPLEMENTED | 최근 실제 일봉으로 BULL/BEAR/SIDEWAYS 및 변동성 상태를 계산하고 PAPER 신호/Outcome에 연결한다. |
| AI Inference | IMPLEMENTED | PAPER_ACTIVE artifact의 feature/weight/intercept를 읽는 런타임 추론기를 Worker에 연결했다. 활성 모델/필수 feature가 없으면 거래를 꾸미지 않고 unavailable을 반환한다. |
| Optimizer | IMPLEMENTED | stop loss, target, holding 외 position weight와 AI threshold mutation을 지원한다. |
| Pre-Market/Intraday provider | BLOCKED_BY_EXTERNAL_DEPENDENCY | 공식 공급자 지원이 확인되지 않아 `PREMARKET_DATA_UNAVAILABLE`/`DATA_UNAVAILABLE`이다. |

## B. 이번 수정 내용

- V2 additive DB migration, 불변 history baseline, Agent Event Bus와 SSE
- Overnight 후보, Pre-Market fail-closed, Opening Range 기반 Morning Agent
- `CHAMPION_PAPER`/`EXPLORATION_PAPER` 계좌와 lineage 분리
- 실제 PAPER 매도, CLOSED 포지션, 상세 Outcome 연속 표시
- 런타임 AI artifact inference, Champion/Challenger promotion·degradation·rollback
- 최신순 거래원장, 실제 Outcome 통계 기반 learned-pattern 카드
- 10개 메뉴 웹 UI와 모바일 API 호환 alias

## C. One-Time Baseline

최초 V2 시작 때 `RESET_AT`(미설정 시 최초 시작 시각)과
`history_baseline_at = RESET_AT - 1 calendar month`를 `app_settings`에 한 번만 저장한다.
다음 날/다음 달 재시작에도 갱신하지 않는다. 일봉, 백테스트, Outcome, 감사·이벤트 기록은 삭제하지 않는다.

## D. 메뉴 변경

대시보드, 종목 분석, 조건검색, 전략 연구, 백테스트, 자동매매(PAPER ONLY),
라이브 에이전트, 거래 원장, 시스템, 설정으로 개편했다. Model/Risk 독립 메뉴만 없앴고
Model 정보는 전략 연구, Risk 결과는 자동매매·이벤트·Outcome에 유지했다.

## E–M. Agent와 자동학습

- Live Agent: SSE 재연결(`Last-Event-ID`/`after_id`), durable DB event, heartbeat, 최대 200줄 UI throttle.
- Terminal: 웹 이벤트와 동일한 구조를 서버 logger에도 출력하며 token/secret/key/account 번호를 마스킹한다.
- Overnight: rebound/momentum/liquidity/risk를 각각 계산하고 설정 가능한 Top N을 저장한다.
- Pre-Market: 실제 provider observation만 저장하고 궤적을 계산한다. 미지원 시 빈 feature와 unavailable 이벤트만 남긴다.
- Morning: 정규장 시작 즉시 매수하지 않는다. 완성된 intraday opening range와 거래량 확인이 없으면 NO_ACTION이다.
- Champion: Gate를 통과한 검증 전략을 운용하며 신호가 없으면 거래하지 않는다.
- Exploration: 별도 1천만원 계좌와 소규모 budget, 동일 safety/liquidity/data gate를 쓴다.
- 학습: 거래마다 무거운 재학습을 하지 않는다. 종료 시 Outcome만 저장하고 배치에서 Dataset → Training → Multi-period Backtest → Walk-Forward → Challenger로 진행한다.

## N–T. 검증·안전·Runtime

- Champion 승격: 실제 Outcome 20건 이상, expectancy > 0, profit factor >= 1.1.
- 강등: 20건 이후 expectancy < 0 또는 PF < 1.0이면 DEGRADED, 이전 Champion이 있으면 rollback.
- Backtest: 기본 1M, D 종가 신호/D+1 시가 진입, 비용·세금·슬리피지, 일별 MTM NAV 및 이상 수익률 audit 유지.
- 실거래: `/live/orders`는 403, `LIVE_TRADING_ENABLED`는 항상 false.
- HYBRID_CLOUD/HYBRID_RESEARCH/STANDALONE_LOCAL은 같은 domain/strategy/risk/execution logic을 사용한다.

## Flow charts

### 1. 전체 Runtime

```mermaid
flowchart LR
  C[HYBRID_CLOUD] --> E[Shared Engine]
  R[HYBRID_RESEARCH] --> E
  L[STANDALONE_LOCAL] --> E
  E --> P[PAPER Only]
  E -. blocked .-> X[Live Order 403]
```

### 2. Agent 전체 구조

```mermaid
flowchart LR
  MC[Market Collector] --> MA[Market Agent]
  MA --> SC[Scanner]
  SC --> ST[Strategy Agent]
  ST --> AI[AI Inference]
  AI --> RK[Risk Agent]
  RK --> PE[PAPER Execution]
  PE --> OC[Outcome]
  OC --> RS[Research Supervisor]
```

### 3. Overnight → Premarket → Morning

```mermaid
flowchart LR
  D[Final daily bars] --> O[Overnight candidates]
  O --> P{Real premarket available?}
  P -- yes --> T[Trajectory features]
  P -- no --> U[PREMARKET_DATA_UNAVAILABLE]
  T --> M{Completed opening range?}
  U --> M
  M -- yes + trigger --> S[Morning signal]
  M -- no --> N[DATA_UNAVAILABLE / NO_ACTION]
```

### 4. 실시간 PAPER Trading

```mermaid
flowchart LR
  S[Signal] --> R{Risk gate}
  R -- blocked --> B[RISK_BLOCKED]
  R -- allowed --> PB[PAPER BUY]
  PB --> O[Position OPEN]
  O --> PS[PAPER SELL]
  PS --> C[Position CLOSED]
  C --> OUT[Outcome saved]
```

### 5. Live Event Streaming

```mermaid
flowchart LR
  A[Agents] --> DB[(agent_events)]
  DB --> SSE[SSE stream]
  SSE --> WEB[Live Agent UI]
  A --> LOG[Structured terminal log]
  WEB -- Last-Event-ID --> SSE
```

### 6. 자동학습

```mermaid
flowchart LR
  O[Outcomes] --> D[Versioned dataset]
  D --> T[Batch training]
  T --> B[1M/3M/6M/1Y backtests]
  B --> W[Walk-Forward]
  W --> C[Candidate / Challenger]
```

### 7. Champion / Challenger

```mermaid
flowchart LR
  X[Exploration] --> CH[Challenger]
  CH --> G{Sample + PF + expectancy gates}
  G -- pass --> CP[Champion]
  G -- fail --> K[Keep testing]
  CP --> D{Degradation gate}
  D -- fail --> RB[Rollback previous champion]
```

## 거래 예시

동일 lineage의 표시 순서는 다음과 같다.

1. `SIGNAL_CREATED`: 왜 샀는가(조건, AI 확률, 시장 상태, entry trigger)
2. `RISK_APPROVED`: 한도와 승인 결과
3. `PAPER_BUY` → `POSITION_OPENED`: 가상 체결가와 수량
4. `PAPER_SELL`: 실제 PAPER 매도가와 매도 사유
5. `POSITION_CLOSED`: 수익률, PnL, 보유 초, CLOSED 상태
6. `OUTCOME_SAVED`: 학습용 Outcome ID 저장

부분 매도는 `POSITION_REDUCED`, 전량 매도만 `POSITION_CLOSED`이다.

## 시장별 자동 운영 순환

한국장과 미국장은 동일한 자동 단계로 운영한다. 실제 증권사 주문은 호출하지 않으며 장중
PAPER 주기만 60초로 실행한다.

| 시장 | 장중 PAPER | 장 마감 복기 | 다음 거래일 후보 탐색 |
|---|---|---|---|
| KR | 09:00~15:30 Asia/Seoul | 15:40 | 16:00 |
| US | 09:30~16:00 America/New_York | 16:10 | 16:30 |

미국장 일정은 `America/New_York` 타임존으로 등록되어 DST를 자동 반영한다. 복기는
`DAILY_MARKET_REVIEW`, 후보 완료는 `NEXT_DAY_CANDIDATES_READY` 이벤트로 영구 저장한다.
다음 거래일 후보는 실시간 시세 공급이 가능한 종목으로 한정하고, 다음날 장중 PAPER
워커가 해당 후보군을 우선 사용한 뒤 전략·AI·위험 한도를 모두 통과한 경우에만 체결한다.

## 수정 파일과 DB Migration

핵심 추가 파일은 `shared/events.py`, `shared/baseline.py`, `agents/inference`,
`agents/overnight`, `agents/premarket`, `agents/morning`, `workers/morning`,
`shared/repositories/champions.py`, `app/api/routes/mobile_compat.py`와 V2 테스트들이다.

Migration `20260812_0002_self_learning_live_agent`는 기존 테이블에 attribution/lineage/detail
열을 가산하고 `agent_events`, `market_candidates`, `premarket_observations`,
`strategy_promotions`를 만든다. 파괴적 drop/truncate는 없다.

## 테스트 보고

- 기존 V1: 43개 유지
- V2 신규: 16개
- 총 64개 통과
- Ruff 전체 통과
- Windows `start.ps1`, `status.ps1`로 실제 프로세스와 API 상태 확인
- Flutter analyze 통과, Flutter 32개 테스트 통과

## Mobile App Status

| 화면/영역 | 상태 | 설명 |
|---|---|---|
| Home/Watchlist | PARTIAL | 기존 Flutter UI 유지. 실제 사용자 watchlist는 단말 저장이다. |
| Scanner/Saved Screener | IMPLEMENTED | `/mobile/screener`, `/mobile/saved-screeners` backend alias 추가. |
| Stock Detail/Chart | IMPLEMENTED | `/mobile/stocks/...` alias로 일봉/quote 연결. |
| Market Discovery | IMPLEMENTED | `/mobile/market/discovery` 호환 endpoint 추가. |
| PAPER/Live Agent/Research | NOT_EXPOSED_IN_MOBILE | 이번 범위는 대규모 mobile rewrite 제외. 웹에서 제공한다. |
| API base URL | CONFIG_REQUIRED | 배포 시 `--dart-define=API_BASE_URL=.../api/v1` 필요. |

다음 단계는 모바일에 PAPER 계좌 읽기 전용 화면과 SSE 표시를 추가하고, Android 실기기에서
접근성/네트워크 보안/백그라운드 복귀를 검증하는 것이다.

## ZIP·미완성·추가 발견 개선사항

두 Runtime ZIP은 `.env`, DB, PID, key를 제외하고 재생성·압축 해제 검증한다.
최종 결과는 다음과 같다.

- `futureco_stock_hybrid_research.zip`: 171,203 bytes, SHA-256 `4A57537322269D210CE92C8F8B1F3A47B2504F91356DA03F79DBB5B2C67B7A8D`
- `futureco_stock_standalone_local.zip`: 171,378 bytes, SHA-256 `D986BD8A0242C1DDCD7ACC44AC3E9CFDAFCC1FAE251B46C7EEECC5962323CC8D`

미완성 항목은 공식 Toss market data 문서 부재로 인한 실제 Collector와 premarket/intraday fetch뿐이다.
공식 문서 없이 endpoint/필드를 추정하지 않았다. 공급자 holiday calendar와 거래소별 DST/임시 휴장,
실시간 quote websocket은 공급자 문서 확보 후 central session/provider interface에 추가해야 한다.

## 최종 상태 Matrix

| 기능 | 상태 |
|---|---|
| 실거래 차단 | IMPLEMENTED |
| One-time baseline / 원시 데이터 보존 | IMPLEMENTED |
| 최신순 ledger/detail | IMPLEMENTED |
| Live Agent / SSE / terminal security | IMPLEMENTED |
| 실시간 PAPER SELL → CLOSED → Outcome | IMPLEMENTED |
| Overnight / Morning decision logic | IMPLEMENTED |
| KR/US 장중 → 복기 → 다음날 후보 자동 순환 | IMPLEMENTED |
| 실제 Pre-Market/Intraday 공급 | BLOCKED_BY_EXTERNAL_DEPENDENCY |
| Champion/Exploration/학습/rollback | IMPLEMENTED |
| AI runtime inference | IMPLEMENTED |
| Market Collector Toss 연동 | BLOCKED_BY_EXTERNAL_DEPENDENCY |
| Mobile 기존 화면 backend 호환 | IMPLEMENTED/PARTIAL (위 Matrix 참조) |

`PAPER ONLY`는 UI 문구가 아니라 backend 강제 불변 조건이다.
