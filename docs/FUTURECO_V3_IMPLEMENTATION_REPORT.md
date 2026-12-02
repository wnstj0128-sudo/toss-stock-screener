# FutureCo Stock V3 구현 및 실전 PAPER 운영 보고서

- 최종 검증 기준: 2026-08-20 (Asia/Seoul)
- 운영 사이트: `https://한국주식.site/`
- 운영 프로필: `HYBRID_CLOUD`
- 안전 모드: `PAPER_ONLY`
- 운영 릴리스: `/opt/futureco-lab/releases/20260819-v3-quant-ops`
- DB 사전 백업: `/opt/stock-agent/backups/pre-v3-20260819-1050.db.zst`

## 1. 결론

V3는 실제 Toss 시세를 관찰해 후보를 만들고, 조건·AI·리스크를 차례로 평가한 뒤 가상 주문만 생성하는 상시 자동 운용 시스템으로 배포됐다. 사용자가 사이트에서 직접 실행해야 하는 버튼은 제거했다. 장중에는 후보와 포지션을 서로 다른 주기로 감시하고, 장 종료 후에는 거래와 미거래 판단을 함께 복기해 Decision Quality 데이터와 연구 대기열을 만든다.

실제 증권사 주문 기능은 코드·설정·API에서 계속 차단된다. 조건이 맞지 않거나 시세·일봉·세션·환율 중 하나라도 검증되지 않으면 `NO_TRADE` 또는 `NO_ORDER`로 종료한다. 거래 수를 보여주기 위한 강제 주문이나 Mock 주문은 만들지 않았다.

2026-08-20 국장에서는 후보 7개가 평가됐으나 당시 원천 일봉이 2026-07-28에 멈춰 있어 모두 `STALE_DAILY_DATA`로 거래하지 않았다. 이후 원천 수집 큐의 우선순위 결함을 수정했고, 핵심 국장 7개와 미장 3개의 일봉을 2026-08-20까지 복구했다. 2026-08-21 후보는 최신 일봉으로 다시 계산됐다.

## 2. 현재 실제 운영 상태

| 항목 | 실제 값 | 설명 |
|---|---|---|
| Runtime Profile | `HYBRID_CLOUD` | 클라우드는 시장 관찰·판단·PAPER 실행 담당 |
| Market Provider | `toss_open_api`, `connected` | 기존 운영 시세 캐시와 읽기 전용 연결 |
| Quote Provider | `toss_open_api` | 체결마다 provider/time/age/price 저장 |
| Quote Freshness | 표본 min 1.275초, avg 81.875초, max 603.275초 | 장 마감·거래 정지성 캐시가 섞인 표본이며 신규 주문은 개별 종목 60초 이하만 허용 |
| PAPER Worker | `PAPER_VALIDATING` | 후보 60초, 포지션 3초, Outcome 10초, PnL 10초 |
| Overnight Worker | KR/US `READY` | 8월 21일 후보 KR 7개, US 3개 생성 |
| Research Worker | Cloud에서는 `NOT_APPLICABLE` | 복기 결과 2건이 연구 PC 큐에 `QUEUED` |
| Champion | 1개 | 운영 검증 전략, 조건 불충족 시 거래 안 함 |
| Exploration | 별도 계좌 1개 | 자본 1천만 KRW, Champion과 분리 |
| Current Positions | 0 | 강제 포지션 없음 |
| Today's Trades | 0 | 실제 조건 통과 주문 없음 |
| Today's Decisions | 7 `NO_TRADE` | 원인 `STALE_DAILY_DATA`; 사후성과 완료 |
| False Positive / Negative | 0 / 2 | NAVER·카카오가 30분 기준 False Negative 후보 |
| Last Signal | 없음 | 억지 신호 미생성 |
| Last PAPER BUY | 없음 | 이전 Apple 주문·포지션 기록은 제거됨 |
| Last PAPER SELL | 없음 | 요구사항 12의 의미대로 실시간 매도·포지션 종료로 표시할 준비 상태 |
| Last Outcome | 없음 | 완료된 실제시장 PAPER 거래가 아직 없음 |
| Last Research Run | KR 일일 복기 2026-08-20 15:40 KST | US 복기는 2026-08-20 05:10 KST 완료 |
| Backtests | 운영 이력 34건 노출 | V3 연구 레지스트리 신규 실행은 아직 0건 |
| First Live PAPER E2E | `AWAITING_FIRST_COMPLETED_TRADE` | 실제시장 매수→매도 완료 전까지 VALIDATED로 표시하지 않음 |
| Service | `active`, `NRestarts=0` | `Restart=always`, watchdog stale worker 0 |

### 8월 21일 최신 후보

| 시장 | Rank | 종목 | 유형 | 점수 |
|---|---:|---|---|---:|
| KR | 1 | SK하이닉스 `000660` | REBOUND | 0.7110 |
| KR | 2 | 현대자동차 `005380` | REBOUND | 0.4761 |
| KR | 3 | 삼성전자 `005930` | MOMENTUM_CONTINUATION | 0.4413 |
| KR | 4 | 카카오 `035720` | MOMENTUM_CONTINUATION | 0.4267 |
| KR | 5 | 기아 `000270` | REBOUND | 0.4247 |
| KR | 6 | NAVER `035420` | MOMENTUM_CONTINUATION | 0.4131 |
| KR | 7 | LG에너지솔루션 `373220` | MOMENTUM_CONTINUATION | 0.3965 |
| US | 1 | 애플 `AAPL` | MOMENTUM_CONTINUATION | 0.4741 |
| US | 2 | 마이크로소프트 `MSFT` | MOMENTUM_CONTINUATION | 0.4614 |
| US | 3 | 엔비디아 `NVDA` | MOMENTUM_CONTINUATION | 0.2964 |

위 Apple은 삭제 대상이었던 과거 주문·포지션이 아니라 8월 21일을 위해 새로 생성된 시장 후보다. 과거 Apple 주문과 열린 포지션은 각각 0건이다.

## 3. 코드·서버 Audit

UI 문구가 아니라 실제 capability, worker, DB 레코드와 API 응답을 기준으로 판정했다.

| 기능 | 상태 | 근거 |
|---|---|---|
| HYBRID_CLOUD | IMPLEMENTED | API·시장·후보·판단·리스크·PAPER·Outcome worker 실행 |
| HYBRID_RESEARCH | IMPLEMENTED | cloud sync, local cache, dataset, training, backtest, walk-forward, optimizer, supervisor 분리 |
| STANDALONE_LOCAL | IMPLEMENTED | 로컬 DB·웹·PAPER·연구 전체 capability와 배포 ZIP 제공 |
| Toss Market Provider | IMPLEMENTED | 운영 Toss 캐시 연결 및 원천 candle 갱신 확인 |
| Quote Freshness | IMPLEMENTED | timestamp/age/freshness 저장·노출, 주문 직전 fail-closed |
| PAPER Worker | IMPLEMENTED | 자동 BUY/SELL, 계좌·주문·포지션 ledger |
| Overnight/Candidate Worker | IMPLEMENTED | 시장별 다음 거래일 후보·점수·rank·이유 저장 |
| Research Worker | IMPLEMENTED | 연구 전용 runtime에서 큐 재개·재시도·중복 방지 |
| SSE | IMPLEMENTED | durable event stream, reconnect cursor, client count |
| Strategy Registry | IMPLEMENTED | 불변 version, definition hash, role/status |
| Model Registry | IMPLEMENTED | 모델·baseline·validation 상태 구조; V3 실데이터 모델은 아직 0개 |
| Champion | IMPLEMENTED | Champion 1개, 개선 margin·표본·cooldown gate |
| Exploration | IMPLEMENTED | 별도 계좌·노출·손실·거래 제한 |
| Position/Order Ledger | IMPLEMENTED | lineage, quote source, currency, sell state/reason |
| Outcome | IMPLEMENTED | trade outcome 및 미거래 future outcome 분리 |
| Decision Quality Dataset | IMPLEMENTED | candidate+decision+reason+future outcome, 전용 sync stream |
| Dataset/Training | IMPLEMENTED | 연구 runtime capability; 현재 cloud queue 2, dataset version 2 |
| Optimizer | IMPLEMENTED | budget, top-K, definition hash dedup, complexity penalty |
| Backtest | IMPLEMENTED | 비용·익일 체결·재현성 metadata; 운영 이력 34개 노출 |
| Walk Forward | IMPLEMENTED | 기간 분리 검증과 promotion gate 입력 |
| Cost Stress | IMPLEMENTED | KR/US cost config와 stress 결과 필드 |
| Research Supervisor | IMPLEMENTED | outcome→dataset→training→validation→challenger 순서 |
| Market Calendar | PARTIAL | DST-aware 평일·정규 세션; 휴장·조기종료 외부 feed 없음 |
| FX | BLOCKED_BY_EXTERNAL_DEPENDENCY | 검증된 FX feed 없음; USD 신규 진입은 fail-closed |
| Bid/Ask execution | BLOCKED_BY_EXTERNAL_DEPENDENCY | 현재 quote feed에 검증된 호가 깊이 없음 |
| Corporate Action | BLOCKED_BY_EXTERNAL_DEPENDENCY | split/dividend/merger/delisting point-in-time feed 없음 |
| Point-in-Time fundamentals | PARTIAL | 가격·신호 시점 고정, 기업 이벤트 전체 이력은 미확보 |
| Survivorship Bias control | PARTIAL | 현재·공식 universe는 있으나 완전한 상폐 이력 없음 |
| Live Broker Trading | NOT_IMPLEMENTED | 의도적으로 금지; API 403, 설정 false, capability false |

## 4. 원본 문제별 수정 기록

### 4.1 사이트에 거래내역과 Live 상태가 보이지 않음

- 문제: 포지션이 없으면 화면이 비어 보이고 worker 동작 여부를 확인하기 어려웠다.
- 원인: 거래 ledger 중심 화면이었고 판단·후보·heartbeat·NO_TRADE가 한 화면에 연결되지 않았다.
- 수정: 운영 콘솔, Live Agent, 항상 보이는 주문 내역, 후보 진행 상태, Decision Quality, worker heartbeat, SSE 상태를 추가했다.
- 테스트: 공개 사이트 대시보드·Live·분석·연구·시스템 페이지와 SSE 연결을 브라우저에서 검증했다.
- 현재 상태: IMPLEMENTED. 주문이 0건이어도 후보·판단 이유·worker·계좌·첫 E2E 대기 상태가 표시된다.

### 4.2 수동 실행과 과도한 초록색 UI

- 문제: 자동 시스템인데 수동 실행 컨트롤이 있었고 전체가 초록색이었다.
- 원인: 초기 연구용 UI와 운영 UI가 혼재했다.
- 수정: 수동 실행 컨트롤을 제거하고 흰색 배경·파란색 상태 강조로 V3 화면을 재구성했다.
- 테스트: 데스크톱 브라우저에서 메뉴 전환, 빈 상태, 표와 카드 레이아웃을 확인했다.
- 현재 상태: IMPLEMENTED.

### 4.3 종목 코드만 보이거나 한국명이 일관되지 않음

- 문제: 코드만 표시돼 사용자가 종목을 즉시 식별하기 어려웠다.
- 원인: provider 이름·instrument 이름·UI fallback 규칙이 분리돼 있었다.
- 수정: API에서 한국명 매핑과 provider 이름을 정규화하고 UI는 항상 `한국명 코드`를 함께 표시한다.
- 테스트: 삼성전자 `005930`, SK하이닉스 `000660`, 애플 `AAPL` 등 공개 화면을 확인했다.
- 현재 상태: IMPLEMENTED.

### 4.4 과거 Apple 거래를 오늘 거래처럼 표시

- 문제: 이전 Apple PAPER 기록이 현재 운영 이력에 섞였다.
- 원인: V3 시작 기준선 이전 ledger를 현재 화면에서 분리하지 못했다.
- 수정: 과거 Apple 주문·열린 포지션을 제거하고 V3 시작 시각을 저장했다. 이후 생성된 Apple 후보는 거래가 아닌 새 연구 후보로 구분한다.
- 테스트: DB에서 과거 Apple 주문 0, 열린 포지션 0을 확인했다.
- 현재 상태: IMPLEMENTED.

### 4.5 HYBRID_RESEARCH가 사이트·동기화에 반영되지 않음

- 문제: 연구 프로필이 패키지에만 있고 운영 데이터 흐름이 불완전했다.
- 원인: cloud sync stream이 trade outcome 위주여서 미거래 판단과 연구 큐를 가져오지 못했다.
- 수정: `decision-quality`, `research-queue` 인증 sync stream과 runtime capability 표시를 추가했다.
- 테스트: 배포 파일·OpenAPI route·ZIP 구조를 검사하고 서비스 재시작 후 route를 확인했다.
- 현재 상태: IMPLEMENTED. 연구 PC가 꺼져 있으면 큐를 보존하고 재접속 시 이어서 처리한다.

### 4.6 백테스트가 아무것도 없음

- 문제: V3 화면에서 기존 운영 백테스트가 보이지 않았다.
- 원인: V3 연구 레지스트리와 기존 운영 백테스트 테이블이 분리돼 있었다.
- 수정: 읽기 전용 compatibility layer로 운영 이력 34건을 함께 노출하고 source/reproducible/engine version을 표시한다.
- 테스트: `/api/v1/lab/backtests`에서 OP-34부터 실제 결과를 조회했다.
- 현재 상태: IMPLEMENTED. V3 신규 연구 backtest는 아직 0건이며 기존 이력과 구분된다.

### 4.7 오늘 모든 후보가 STALE_DAILY_DATA로 거래되지 않음

- 문제: 실시간 quote가 있었지만 후보 7개가 모두 일봉 stale로 차단됐다.
- 원인: 원천 history worker가 장기 백필 미완료 종목을 먼저 처리해, 265개 봉을 이미 가진 핵심 종목이 7월 28일 이후 갱신되지 않았다.
- 수정: history queue를 `오래된 기존 데이터 → 시가총액 우선 → 장기 백필` 순서로 바꾸고 worker를 재시작했다. 후보 10개 일봉을 8월 20일까지 복구하고 8월 21일 후보를 재생성했다.
- 테스트: DB의 각 핵심 종목 최신 일자와 Toss candle HTTP 200을 확인했다. worker 서비스는 active다.
- 현재 상태: IMPLEMENTED. 오늘의 stale 판단은 감사 이력으로 보존되고 다음 세션은 최신 데이터로 평가한다.

## 5. 발전 기능 설명

### 5.1 Horizon 기반 포지션 수명

- 기능: SCALPING, INTRADAY, SWING, OVERNIGHT_REBOUND, MORNING_MOMENTUM을 거래마다 저장한다.
- 왜 필요한가: 단타 포지션이 다음 날까지 남거나 서로 다른 보유 전략의 성과가 섞이는 문제를 막는다.
- 어떻게 동작하는가: scalping·intraday는 기본 overnight 금지, scalping 기본 최대 20분, swing만 기본 overnight 허용이다. time/session/trailing/stop/target 조건이 PAPER SELL을 만든다.
- 어떤 데이터 사용: 전략 정의, 진입 시각, 현재 quote, 세션 종료까지 남은 시간, 최고가·MFE·MAE.
- 학습 반영: horizon별 outcome과 sell reason을 별도 집계한다.
- 실제 상태: IMPLEMENTED.

### 5.2 미거래 판단 학습

- 기능: 거래하지 않은 후보도 decision reason과 미래 5·10·30·60분 수익률, MFE, MAE를 저장한다.
- 왜 필요한가: 체결된 종목만 학습하는 selection bias를 줄인다.
- 어떻게 동작하는가: 같은 후보·전략 판단을 갱신하고 future outcome worker가 quote를 관찰해 완료한다.
- 어떤 데이터 사용: 후보 rank/type/score, feature snapshot, quote timestamp, NO_TRADE reason.
- 학습 반영: 강한 상승을 놓치면 False Negative, 매수 후 약세면 False Positive 후보로 분류한다.
- 실제 상태: 오늘 10개 관측 sample, False Negative 2개, quality 상태 `SAMPLE_LOW`.

### 5.3 전체 Trade Lineage

- 기능: candidate→signal→decision→risk→buy order→position→sell order→outcome→dataset version을 연결한다.
- 왜 필요한가: 주문 결과만으로는 왜 매수·매도했는지 재현할 수 없다.
- 어떻게 동작하는가: 각 테이블에 상위 ID와 strategy version/horizon/data environment를 저장하고 상세 API가 timeline을 조합한다.
- 어떤 데이터 사용: immutable IDs, event payload, quote source, risk evaluation, sell trigger.
- 학습 반영: orphan이 없는 완료 trade만 승격용 real-market outcome에 포함한다.
- 실제 상태: IMPLEMENTED; 첫 완료 거래가 없어 실제 full trace 검증은 대기 중.

### 5.4 Champion/Exploration과 승격 안전장치

- 기능: 검증 전략과 탐색 전략의 계좌·자본·예산을 분리한다.
- 왜 필요한가: 실험이 Champion 성과와 리스크를 오염시키는 것을 막는다.
- 어떻게 동작하는가: 개선 margin, 최소 PAPER sample, elapsed time, cooldown, walk-forward, cost stress를 모두 통과해야 transaction 안에서 승격한다.
- 어떤 데이터 사용: expectancy, PF, MDD, Sharpe, Sortino, trade count, stability, definition hash.
- 학습 반영: 기준 미달은 reject, 성능 악화는 degraded, 이전 Champion이 있으면 rollback event를 기록한다.
- 실제 상태: 구조 IMPLEMENTED; 표본 부족으로 자동 승격 실행 사례는 아직 없음.

### 5.5 Fail-closed 실행 현실성

- 기능: 실제 quote라 해도 신선도·세션·가격·tradable·급변·FX를 모두 확인한다.
- 왜 필요한가: 오래된 가격이나 통화 가정으로 가짜 수익을 만들지 않기 위해서다.
- 어떻게 동작하는가: 하나라도 실패하면 신규 BUY만 차단한다. 기존 포지션 monitor와 안전 SELL은 계속 가능하다.
- 어떤 데이터 사용: provider, quote timestamp/age/price, market session, currency/FX, risk limit.
- 학습 반영: 차단 reason과 이후 시장 결과가 Decision Quality 데이터에 들어간다.
- 실제 상태: IMPLEMENTED; FX·bid/ask·휴장 feed는 외부 의존으로 명시.

## 6. Agent 및 Worker

| Agent/Worker | 역할 | 입력 | 출력 | 실행 주기 | Runtime | 실패 처리 | 학습 연결 |
|---|---|---|---|---|---|---|---|
| Market Collector | 운영 quote 상태 수집 | Toss cache | provider heartbeat | 60초 | CLOUD/LOCAL | DOWN이면 신규 BUY 차단 | latency/data quality |
| Overnight Candidate | 다음날 후보 순위화 | 최종 일봉·실시간 watchlist | candidate+reason+rank | KR/US 장 종료 후 | CLOUD/LOCAL | 데이터 없으면 0개·상태 기록 | rank/type 성과 |
| Paper Decision | 조건·AI·리스크 평가 | candidate·snapshot·quote | BUY/NO_TRADE | 60초 | CLOUD/LOCAL | 예외 rollback, fail closed | Decision Quality |
| Position Monitor | stop/target/session 감시 | open position·quote | PAPER SELL·snapshot | 3초 | CLOUD/LOCAL | 신규 entry와 분리해 계속 시도 | sell reason/MFE/MAE |
| Candidate Outcome | 미거래 미래성과 관찰 | decision·quote | 5/10/30/60m, MFE/MAE | 10초 | CLOUD/LOCAL | 미완료 유지·다음 cycle 재개 | FP/FN |
| Daily Review | 시장별 일일 복기 | order·outcome·decision | review·dataset version·queue | 장 종료 후 | CLOUD/LOCAL | 중복 key로 idempotent | research queue |
| Research Sync | cloud 증분 동기화 | authenticated streams | local cache cursor | 설정 주기 | RESEARCH | backoff·cursor 유지 | 전 데이터셋 |
| Dataset Agent | 학습셋 materialize | outcome+decision quality | versioned dataset | queue | RESEARCH/LOCAL | leakage gate 실패 처리 | training |
| Training Agent | horizon별 모델 학습 | dataset version | model candidate | queue | RESEARCH/LOCAL | baseline 미달 reject | registry |
| Backtest/Walk Forward | OOS 검증 | strategy/model/data | metrics·warnings | queue | RESEARCH/LOCAL | anomaly 표시 | promotion gate |
| Optimizer | 제한된 후보 탐색 | research evidence | top-K challenger | queue | RESEARCH/LOCAL | hash dedup·budget 제한 | challenger |
| Research Supervisor | 순서·재시도 조정 | research queue | status transition | queue | RESEARCH/LOCAL | 최대 3회 후 FAILED | Champion 유지 |
| Watchdog | heartbeat 감시 | AgentState | READY/DEGRADED/OFFLINE | 30초 | CLOUD/LOCAL | stale worker 경고 | 운영 품질 |

## 7. 자동 학습의 실제 흐름

- Trade Outcome 학습: 완료된 BUY/SELL의 순손익, 비용, 보유 시간, MFE/MAE, 매도 이유를 저장한다.
- NO_TRADE 학습: 거절된 후보의 이유와 이후 가격 경로를 동일 비중의 판단 자료로 만든다.
- False Positive: BUY 뒤 손실 또는 목표 전 손절 후보를 전략·시장·시간대별로 집계한다.
- False Negative: NO_TRADE 뒤 기준 이상 상승한 후보를 reason별로 집계한다.
- Dataset Version: 원천 decision ID 범위와 config hash로 version을 고정한다.
- AI Training: horizon별 target과 baseline을 비교하고 OOS·calibration이 나쁘면 배제한다.
- Strategy Optimization: 탐색 budget과 complexity penalty 안에서 top-K만 보존한다.
- Champion/Challenger: 동일 시장·horizon에서만 비교한다.
- Promotion: 최소 sample, 개선 margin, walk-forward, cost stress, paper performance, cooldown을 모두 요구한다.
- Degradation: 실거래 PAPER 성과가 하한 아래면 신규 entry를 멈추고 기존 position monitoring은 유지한다.
- Rollback: registry transaction 실패나 성능 악화 시 이전 Champion을 유지하고 from/to/reason/metric/time을 기록한다.

```mermaid
flowchart TD
    A[Candidate] --> B[Decision]
    B -->|BUY| C[PAPER Trade]
    B -->|NO TRADE| D[Rejected Candidate]

    C --> E[Trade Outcome]
    D --> F[Future Market Outcome]

    E --> G[Decision Dataset]
    F --> G

    G --> H[Training / Optimizer]

    H --> I[Candidate Strategy]

    I --> J[Backtest]
    J --> K[Walk Forward]
    K --> L[Paper Challenger]

    L --> M{Better than Champion?}

    M -->|YES| N[Promote]
    M -->|NO| O[Reject]
```

```mermaid
flowchart TD
    M[Real Market] --> C[Candidate]
    C --> S[Signal]
    S --> A[AI]
    A --> R[Risk]
    R --> D{Decision}
    D -->|PAPER BUY| P[Open Position]
    P --> U[3s Position Monitor]
    U -->|PAPER SELL| O[Trade Outcome]
    D -->|NO_TRADE| F[Future Market Outcome]
    O --> L[Learning Queue]
    F --> L
```

## 8. Runtime 상태 Matrix

| 기능 | HYBRID CLOUD | HYBRID RESEARCH | STANDALONE |
|---|---|---|---|
| Real Market Data | IMPLEMENTED | IMPLEMENTED (동기화 cache) | PARTIAL (provider 설정 필요) |
| Candidate Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Candidate Reason | IMPLEMENTED | IMPLEMENTED (sync) | IMPLEMENTED |
| NO_TRADE Logging | IMPLEMENTED | IMPLEMENTED (sync) | IMPLEMENTED |
| False Negative Learning | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Signal Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| AI Inference | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Risk Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| PAPER BUY | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Position Monitor | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| PAPER SELL | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Strategy Horizon | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Scalping Session Exit | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Trade Lineage | IMPLEMENTED | IMPLEMENTED (sync) | IMPLEMENTED |
| Outcome | IMPLEMENTED | IMPLEMENTED (sync) | IMPLEMENTED |
| Champion | IMPLEMENTED | IMPLEMENTED (registry/research) | IMPLEMENTED |
| Exploration | IMPLEMENTED | IMPLEMENTED (analysis) | IMPLEMENTED |
| Dataset | PARTIAL (version+queue) | IMPLEMENTED | IMPLEMENTED |
| Training | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Optimizer | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Backtest | IMPLEMENTED (read API) | IMPLEMENTED | IMPLEMENTED |
| Walk Forward | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Promotion | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Rollback | IMPLEMENTED (registry apply) | IMPLEMENTED (decision) | IMPLEMENTED |
| SSE | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Terminal/Audit | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Live Trading Block | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |

## 9. 시간표와 사용자가 보게 되는 동작

국장과 미장은 같은 상태 기계로 각각의 현지 세션을 사용한다.

1. 장중: 60초마다 후보·전략을 평가하고, 열린 포지션은 3초마다 stop/target/trailing/session 종료를 검사한다.
2. 조건 통과: 실제 quote와 risk를 다시 검증한 뒤 PAPER BUY를 기록한다.
3. 조건 미통과: `NO_TRADE`와 이유를 기록하고 이후 5·10·30·60분 성과를 추적한다.
4. 장 종료: 거래·미거래·승패·MFE/MAE·FP/FN·rank·regime·시간대·매도 이유를 복기한다.
5. 다음날 탐색: 최신 일봉으로 다음 거래일 후보를 rank/type/reason과 함께 저장한다.
6. 연구 PC OFF: cloud 운용은 계속되고 연구 job은 `QUEUED`로 쌓인다.
7. 연구 PC ON: Decision Quality까지 증분 동기화해 dataset→training→backtest→walk-forward→challenger를 재개한다.

따라서 “내일 바로 실시간 거래를 볼 수 있는가”에 대한 정확한 답은 다음과 같다. 내일 사이트에서 후보 평가와 BUY/NO_TRADE 판단은 자동으로 볼 수 있다. 실제 조건·시세·리스크가 모두 통과하면 PAPER BUY와 포지션, PnL, PAPER SELL이 실시간으로 표시된다. 조건이 맞지 않으면 거래를 조작해 만들지 않고 NO_TRADE 이유와 놓친/피한 결과를 보여준다. 미국 신규 진입은 검증된 FX feed가 연결되기 전까지 안전하게 차단된다.

## 10. 성능·DB·보안·테스트

### API 성능 표본

| Endpoint | 평균 | p95 |
|---|---:|---:|
| Operations console | 10.01 ms | 49.73 ms |
| Live overview | 7.16 ms | 12.36 ms |
| Decisions | 2.72 ms | 5.36 ms |
| Orders | 3.15 ms | 4.34 ms |

- DB index: orders, positions, outcomes, agent events, candidates, signals, decisions의 운영 조회 index 확인·보강.
- SSE: 접속 client 수 노출, durable cursor 재연결, 매 tick 무제한 로그 금지.
- 서비스: graceful shutdown 10초, stop timeout 15초, restart always, no-new-privileges, 제한된 write path.
- 보안: 실제 broker order API 비활성, live trading capability false, 릴리스 ZIP secret scan 통과.
- 테스트: backend `71 passed`; ruff 전체 통과; JavaScript syntax 통과.
- 공개 브라우저 QA: 대시보드·Live·분석·연구·시스템·SSE 확인.
- First real E2E: 강제 거래 없이 첫 실제시장 완료 PAPER 거래를 기다리는 중.

## 11. 릴리스 산출물

| 파일 | 크기 | SHA-256 |
|---|---:|---|
| `futureco_stock_hybrid_research.zip` | 199,266 bytes | `965AA8EC6D9262B3011C7B91A4A7E0B1ADF228A480CCD43F10291FA5C5823C11` |
| `futureco_stock_standalone_local.zip` | 199,475 bytes | `074E74EBF9B34BC16D3F26912C477BC9E7A87596B63DE7C5EF4A0A9345B72D9E` |

두 ZIP 모두 구조 검사와 secret filename/content scan을 통과했다. DB migration은 additive이며 사전 압축 백업을 보존한다.

## 12. 모바일 API 준비 상태

모바일이 별도 계산 로직을 만들 필요 없이 다음 API를 그대로 사용할 수 있다.

- Live Agent overview: 후보, quote, 세션, 포지션, 판단 요약
- Candidate/Decision: rank, reason, matched condition, future outcome
- Position/Order: PAPER BUY/SELL, PnL, holding time, stop/target
- Trade Detail: full lineage timeline
- Learning Status: queue, dataset, training, model, backtest 상태
- SSE: 실시간 event cursor와 재연결

## 13. 남은 외부 의존성과 정직한 제한

- 검증된 미국 FX feed가 없으므로 USD 신규 PAPER 진입은 `FX_NOT_AVAILABLE`로 차단한다.
- 공식 휴장·조기 종료 calendar feed가 없어 weekday/DST 규칙 이상을 COMPLETE로 표시하지 않는다.
- split/dividend/merger/delisting point-in-time feed가 없어 대규모 장기 연구의 corporate action 완전성은 보장하지 않는다.
- bid/ask·호가 깊이가 없어 quote 체결을 실제 호가 체결처럼 과장하지 않는다.
- V3 모델·전략 승격은 실제 sample이 쌓이기 전까지 수행하지 않는다.
- 첫 실제시장 PAPER 매수·매도 전체 lineage가 완성되기 전에는 `LIVE PAPER E2E VALIDATED`로 표시하지 않는다.

현재 시스템의 핵심은 “거래를 많이 만드는 것”이 아니라, 거래해야 할 때와 거래하지 말아야 할 때를 실제 데이터로 함께 기록하고 다음 판단을 개선하는 것이다.
