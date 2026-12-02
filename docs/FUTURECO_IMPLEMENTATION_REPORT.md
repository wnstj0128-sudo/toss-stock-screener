# FutureCo Stock — Autonomous Quant Research Lab 구현 보고서

기준일: 2026-08-10  
안전 등급: **PAPER ONLY — LIVE TRADING PERMANENTLY BLOCKED**

## 1. 기존 구조 감사

### Local 저장소

작업 전 저장소는 `backend/` FastAPI, SQLite, pandas/numpy 조건 엔진과
`mobile/` Flutter 앱으로 구성돼 있었다. Local에 실제 존재했던 것은 다음이다.

- 국내/미국 Mock 40종목 × 150영업일 seed
- `instruments`, `daily_bars`, `technical_indicators`, `technical_signals`
- 34개 Condition type과 Registry 기반 Scanner
- 저장 검색 CRUD, 종목/일봉/quote API, Flutter Scanner/차트 UI
- 교체 경계만 있는 Mock/Toss market provider
- `RuleBasedAI` 인터페이스
- 생성만 하고 시작하지 않던 APScheduler와 로그만 남기던 market job

Local에는 Web frontend, Strategy Registry, Model Registry, 주문/포지션 원장,
Risk Engine, Backtest, Walk-Forward, Training, Optimizer, 자동 PAPER Worker가 없었다.
`TossMarketDataProvider`도 공식 endpoint/schema가 미매핑된 501 경계였다.

### 실제 배포 Web/API에서 관찰된 기능

배포 서버는 Local과 다른 코드베이스였다. 공개 API/화면을 읽기 전용 감사한 결과,
배포에는 Web, 전체 종목 Universe, 전략 템플릿, Backtest 원장, PAPER 계좌,
Risk limit, AI candidate 이력이 있었지만 해당 소스는 현재 저장소에 없었다.

- 배포 Engine은 PAPER/RUNNING으로 보였지만 반복 execution worker는
  `NOT_IMPLEMENTED`, 마지막 전략 실행은 없었다.
- 실거래/주문 API는 비활성, live mode 목록은 비어 있었다.
- 최신 장기 Backtest는 다음 봉 체결과 비용을 표시했지만 Daily MTM NAV,
  Walk-Forward/OOS, FX/시장별 세부 비용, PAPER validation이 없었다.
- 과거 `260.84%` 결과는 UI에서 invalid로 분류됐으나 원본 실행 코드/원장이 없어
  정확한 계산 Bug를 Local에서 재현하거나 패치할 수 없었다.
- Scanner 조건을 Strategy로 직접 넘기는 연결과 자동 PAPER Worker가 없었다.

따라서 배포 코드를 덮어쓰거나 거짓으로 통합하지 않았다. 기존 Local API/모바일을
보존하고, 감사 가능한 새 공유 코어를 Local 저장소에 additive하게 구현했다. AWS
실서버 배포는 자격 증명과 배포 소스가 범위에 없어서 수행하지 않았다.

## 2. 최종 Architecture

```mermaid
flowchart LR
    subgraph AWS["HYBRID_CLOUD · 24/7"]
      CW["Web/API"] --> CO["Operational DB"]
      MC["Read-only Market Collector"] --> FA["Feature/Agents"]
      FA --> PW["Risk → PAPER Worker → Outcome"]
      PW --> CO
    end
    subgraph PC["HYBRID_RESEARCH · Local PC"]
      SY["HTTPS Incremental Sync"] --> LC["SQLite Research Cache"]
      LC --> RR["Dataset/Training/Backtest/Walk/Optimizer"]
      RR --> SY
    end
    subgraph ONE["STANDALONE_LOCAL · One PC"]
      LW["Web/API/Local DB"] --> ALL["Operational + Research Workers"]
    end
    CO <-->|"Token · cursors · retry queue"| SY
    CORE["Shared Feature · Strategy · Risk · Execution · Cost · Backtest"]
    CORE --- AWS
    CORE --- PC
    CORE --- ONE
    CORE -. "Permanent block" .-> LIVE["Live broker/order"]
```

세 Profile은 `shared/runtime.py`의 불변 capability matrix를 사용한다. Feature,
StrategyEvaluator, 비용, Risk, PAPER fill, Backtest execution, Dataset target,
Walk-Forward와 score 로직을 복제하지 않는다.

## 3. VERSION A — HYBRID

### AWS: HYBRID_CLOUD

Web/API, Operational DB, Market/Scanner/Strategy/Risk/PAPER/Outcome Agent,
가벼운 inference 경계, Registry, Audit만 켠다. Training, Optimizer, 대규모
Backtest, Walk-Forward는 capability에 존재하지 않아 API에서도 실행을 거절한다.

```mermaid
flowchart LR
    T["Toss read-only market data"] --> C["HYBRID_CLOUD"]
    C --> DB["Operational DB"]
    C --> P["Automatic PAPER validation"]
    P --> O["Outcome"]
    DB --> E["HTTPS incremental export"]
    E --> L["HYBRID_RESEARCH cache"]
    L --> R["Heavy research"]
    R --> Q["Durable retry queue"]
    Q --> I["Candidate metadata import"]
    I --> DB
```

현재 공개 Toss adapter가 미구현이므로 실제 시세 수집은 **PARTIAL**이다. `mock`은
엔진 검증용으로 명시되며 실제 시장 데이터라고 표시하지 않는다.

### Local PC: HYBRID_RESEARCH

15분마다 HTTPS Bearer token으로 `market-data`, `features`, `paper-outcomes`,
`strategies`, `models`를 cursor 이후만 내려받는다. SQLite
`research_cache_records`가 Local Research Cache 역할을 한다. 업로드 실패 결과는
`sync_cursors.pending_payloads`에 남고 재시도한다. PC가 꺼져도 Cloud 기능은 독립적이다.

Candidate upload는 정량 결과를 안전하게 수신하는 단계까지 구현됐다. Cloud에서
Candidate Strategy/Model artifact를 자동 병합·활성화하는 것은 의도적으로 하지 않고
`ResearchResult`로 수신한 뒤 Gate/승인을 요구한다.

## 4. VERSION B — STANDALONE_LOCAL

Local SQLite 하나에 Operational 원장과 Research metadata/cache를 함께 두고 Repository
경계로 접근한다. FastAPI가 `/lab/` 정적 Web과 `/api/v1/lab/*` API를 제공하며,
APScheduler가 collector/PAPER/research batch를 Profile capability에 맞게 시작한다.

- Scanner 조건을 그대로 immutable Strategy Version으로 저장
- PAPER_ACTIVE 전략만 거래시간에 반복 평가
- stale/delayed quote, 중복, 현금/포지션/노출/손실 오류 시 fail closed
- 가상 주문/포지션/Outcome 저장
- 장 종료 후 Dataset/Training/Backtest/Walk/Optimizer batch
- Candidate는 자동 실거래가 아니라 승인 전 `PAPER_CANDIDATE`

Node, Docker, 외부 DB가 필요하지 않는다. 공식 read-only 실제 시세 adapter가 완성되기
전에는 Mock seed만 동작하므로 시장 수집 기능은 **PARTIAL**이다.

## 5. Agent Flow

```mermaid
flowchart LR
    M["Market Agent"] --> S["Scanner Agent"]
    S --> ST["Strategy Agent"]
    ST --> R["Risk Agent · fail closed"]
    R -->|"allowed"| P["Paper Execution Agent"]
    R -->|"blocked"| A["Audit Log"]
    P --> POS["Virtual Position"]
    POS --> X["Exit"]
    X --> O["Outcome Agent"]
    O --> DB["Outcome DB"]
    R -. "no code path" .-> L["Live order"]
```

### Market Agent

- 역할: benchmark 추세/변동성으로 BULL, BEAR, SIDEWAYS와 volatility regime 산출
- 입력: 시간순 benchmark close
- 처리 로직: 20개 return, trend, 표준편차 기반 결정론적 score
- 출력: `market_regime`, `volatility_regime`, `market_score`
- 실행 위치: HYBRID_CLOUD, STANDALONE_LOCAL
- 실행 주기: Scanner cycle 전 사용 가능
- 실패 시 처리: UNKNOWN regime; 주문 승인을 확대하지 않음

운영 Worker의 benchmark 연결은 아직 **PARTIAL**이며 기본 regime은 UNKNOWN이다.

### Scanner Agent

- 역할: 기존 ConditionRegistry로 후보 탐색
- 입력: point-in-time snapshot, Strategy Definition
- 처리 로직: 중첩 AND/OR와 동일 Condition strategy 평가
- 출력: symbol, matched conditions, scanner score, snapshot
- 실행 위치: HYBRID_CLOUD, STANDALONE_LOCAL
- 실행 주기: 기본 3분 Config
- 실패 시 처리: cycle ERROR, 신규 주문 없음

### Strategy Agent

- 역할: 기술 전략 중심 BUY/HOLD/EXIT/NO_ACTION 결정
- 입력: Scanner 후보, Strategy Version, optional AI probability/status, regime
- 처리 로직: final bar 확인, 동일 evaluator, PAPER_ACTIVE AI만 filter로 허용
- 출력: action, strategy hash, feature snapshot
- 실행 위치: HYBRID_CLOUD, STANDALONE_LOCAL
- 실행 주기: Scanner cycle
- 실패 시 처리: NO_ACTION 또는 cycle ERROR

### Risk Agent

- 역할: 모든 PAPER 주문 직전 한도 검사
- 입력: quote/order, cash/equity/open position/daily state
- 처리 로직: stale/delayed, emergency, idempotency, duplicate entry, position 5%,
  exposure 30%, 최대 5종목, 일 10주문, 일손실 1%, 이상가격 검사
- 출력: allowed/code/reason
- 실행 위치: HYBRID_CLOUD, STANDALONE_LOCAL
- 실행 주기: 주문마다
- 실패 시 처리: `RISK_ENGINE_ERROR`, 신규 주문 차단

### Paper Execution Agent

- 역할: 시장가격에 configurable slippage/fee/tax를 적용한 가상 체결
- 입력: PAPER order와 Risk 승인
- 처리 로직: BUY/SELL 방향별 fill price, 비용, cash change 계산
- 출력: `execution_mode=PAPER`인 fill
- 실행 위치: HYBRID_CLOUD, STANDALONE_LOCAL
- 실행 주기: 승인 신호 발생 시
- 실패 시 처리: 원장 transaction rollback; 실제 Broker fallback 없음

### Outcome Agent

- 역할: 종료된 PAPER 거래의 학습 가능한 결과 생성
- 입력: entry/exit, 시간, 비용, high/low excursion, Strategy/Model/regime/snapshot
- 처리 로직: gross/net return, MFE/MAE, holding minute/day 계산
- 출력: `paper_trade_outcomes`
- 실행 위치: HYBRID_CLOUD, STANDALONE_LOCAL
- 실행 주기: 청산 즉시
- 실패 시 처리: position/order transaction rollback

### Dataset Agent

- 역할: 중복 제거, missing 검사, point-in-time feature와 target 생성
- 입력: Cloud cache 또는 Local DB의 adjusted daily bars와 PAPER Outcome 확장점
- 처리 로직: 날짜/종목 정렬, 20-bar warmup, SHA-256 Dataset Version
- 출력: matrix, label, version, quality report
- 실행 위치: HYBRID_RESEARCH, STANDALONE_LOCAL
- 실행 주기: 장 종료 후 batch
- 실패 시 처리: 기존 Model 유지, job FAILED

### Training Agent

- 역할: 5거래일 후 상승 확률 baseline logistic model 학습
- 입력: versioned dataset
- 처리 로직: 시간순 80/20, train-only scaling, baseline 비교, L2 gradient descent
- 출력: weights, metrics, feature importance, VALIDATED/REJECTED
- 실행 위치: HYBRID_RESEARCH, STANDALONE_LOCAL
- 실행 주기: batch; 거래마다 재학습 금지
- 실패 시 처리: REJECTED, 기존 PAPER_ACTIVE Model 유지

### Backtest Agent

- 역할: 1M/3M/6M/1Y/ALL/CUSTOM 이벤트 기반 검증
- 입력: Strategy Version, point-in-time daily bars, cost/risk config
- 처리 로직: D signal → D+1 open, cash/position ledger, conservative intrabar,
  Daily MTM NAV, anomaly detector
- 출력: metrics/trades/nav/assumptions/skipped/status
- 실행 위치: HYBRID_RESEARCH, STANDALONE_LOCAL
- 실행 주기: 요청/자동 연구 batch
- 실패 시 처리: FAILED 또는 BACKTEST_REQUIRES_AUDIT; 승격 금지

### WalkForward Agent

- 역할: 시간순 train/test rolling OOS 검증
- 입력: Strategy, bars, train/test/step size
- 처리 로직: train end < test start assert, warmup 후 OOS trade/NAV만 score
- 출력: windows, OOS score, PASSED/REJECTED
- 실행 위치: HYBRID_RESEARCH, STANDALONE_LOCAL
- 실행 주기: 1Y 단계 이후
- 실패 시 처리: REJECTED

### Optimizer Agent

- 역할: 기존 전략을 덮어쓰지 않고 stop/take/holding candidate 탐색
- 입력: parent Strategy Version과 parameter grid
- 처리 로직: 각 candidate 전체 Backtest, trade/anomaly penalty score, 정렬
- 출력: 새 Strategy Definition과 parent hash
- 실행 위치: HYBRID_RESEARCH, STANDALONE_LOCAL
- 실행 주기: 장 종료/자동 연구
- 실패 시 처리: 기존 PAPER_ACTIVE Strategy 유지

MA/RSI/Volume/ADX/ATR threshold의 일반화된 대규모 search space는 evaluator schema가
수용하지만 현재 자동 grid는 stop/take/holding에 집중해 **PARTIAL**이다.

### Research Supervisor

- 역할: 주관적 LLM 판단 없이 정량 Gate로 Candidate 판정
- 입력: 기간별 Backtest, Walk score, cost stress, paper score
- 처리 로직: configurable recent weight, MDD/PF/trade count/anomaly/stability gate
- 출력: PAPER_CANDIDATE 또는 REJECTED, score/reasons/components
- 실행 위치: HYBRID_RESEARCH, STANDALONE_LOCAL
- 실행 주기: 연구 loop 마지막
- 실패 시 처리: REJECTED; 자동 활성화 없음

## 6. 자동학습 방식

```mermaid
flowchart TD
    O["PAPER Outcome batch"] --> D["Dataset Agent"]
    D --> T["Time-ordered Training"]
    D --> B1["1M"] --> B3["3M"] --> B6["6M"] --> B12["1Y"]
    B12 --> W["Walk-Forward OOS"]
    W --> C["Cost Stress 0.1/0.2/0.3%"]
    T --> S["Research Supervisor"]
    C --> S
    S -->|"PASS"| P["PAPER_CANDIDATE"]
    S -->|"FAIL"| R["REJECTED"]
    P --> V["New Strategy/Model Version"]
    V --> PV["PAPER validation"]
```

- 학습 Target: 기본 5거래일 후 adjusted close 상승 여부
- Horizon: Config/Agent에서 1, 3, 5, 10일 허용
- Feature: 1일 return, MA5/20 gap, volume ratio 20, high-low range, RSI14
- Dataset Version: feature version + horizon + matrix/label SHA-256
- Split: 시간순 80% Train / 20% Validation, shuffle 없음
- Baseline: Train majority class의 Validation accuracy
- Metrics: accuracy, balanced accuracy, precision, recall, F1, ROC AUC
- Reject: 30행 미만, 단일 class, balanced accuracy < 0.52, baseline 미달
- Registry: immutable model key/version + dataset/feature/기간/metrics/artifact/status
- AI 연결: 기술 조건이 먼저 match하고 PAPER_ACTIVE model probability threshold가
  있을 때만 filter. REJECTED model은 신호에 영향 없음.
- 재학습: 기본 장 종료 후 batch. 거래별 즉시 재학습 없음.
- Outcome 반영: PAPER Outcome table에 Strategy/Model/regime/feature/MFE/MAE 저장.
  현재 Dataset matrix에 Outcome row를 직접 join하는 분석 feature는 확장점이며 **PARTIAL**.
- Candidate 승격: Backtest → Walk → Cost Gate를 통과해 PAPER_CANDIDATE가 된 뒤
  별도 승인 API로만 PAPER_ACTIVE.

## 7. Backtest 감사와 수정

기존 Local에는 Backtest 코드 자체가 없어 장기 수익률 Bug를 찾을 대상이 없었다.
배포의 invalid 260.84% run은 원본 소스/원장 부재로 정확한 원인을 찾지 못했다.
기간을 1개월로 줄여 숨기지 않고 새 Engine에 다음 방어를 독립 구현했다.

- Look-ahead: snapshot은 해당 날짜까지의 bars만 받음
- Same-bar entry 금지: D final close signal, D+1 open fill
- Duplicate: pending signal, position, order idempotency 별도 차단
- Capital: fill/fee만큼 cash 즉시 차감, 청산 전 재사용 불가
- Position sizing: fee/slippage budget까지 포함, 종목/총 exposure 한도
- Gap: stop/take를 건너뛴 open으로 체결
- 같은 봉 SL/TP: 보수적으로 Stop 우선
- Fee/Tax/Slippage: 매 체결/거래 원장에 분리
- NAV: open position을 매일 close Mark-to-Market
- MDD/Sharpe/Sortino: Daily NAV 기반
- 이상값: Return/CAGR/PF/single trade/NAV/exposure 검사 후
  `BACKTEST_REQUIRES_AUDIT`, 승격 금지
- 기간: 1M 기본, 3M/6M/1Y/ALL/CUSTOM API/UI
- Walk-Forward: future train assert와 OOS window
- Cost stress: slippage 0.1/0.2/0.3%

계속 남는 데이터 한계:

- survivorship/delisting은 공급 데이터 품질에 의존
- feature는 adjusted close를 쓰지만 raw OHLC 기업행사 체결 재구성은 **PARTIAL**
- 한국/미국 fee/tax 분리는 있으나 SEC fee/환율/다중 기준통화는 **NOT_IMPLEMENTED**
- 공휴일은 provider calendar가 필요하며 기본 market hours는 주말+정규장만 처리

## 8. 실거래 영구 차단

- `shared/safety.py`의 live adapter는 submit/cancel 모두 예외만 발생
- capability matrix의 `LIVE_TRADING`은 모든 Profile에서 항상 false
- `Settings.enable_order_api`와 `live_trading_enabled`는 상수 false
- `LIVE_TRADING=true`, `ENABLE_ORDER_API=true` 환경변수를 읽지 않음
- `POST /api/v1/lab/live/orders`는 어떤 payload/Profile에서도 403
- HYBRID_CLOUD의 전략/PAPER/Worker 변경 API는 별도 `LAB_ADMIN_TOKEN` Bearer 인증
- 차단 요청은 `LIVE_TRADING_BLOCKED` Audit Log 기록
- Frontend에는 live mode/계좌번호 입력이 없고 모든 원장은 PAPER label
- 실제 Broker library/adapter/endpoint가 없음

Safety test가 실패하면 release 검증을 통과하지 않도록 했다.

## 9. Web/UI

FastAPI 정적 파일로 제공해 Windows 배포에 Node를 요구하지 않는다.

- Dashboard, Scanner → Strategy, 자동 연구, Backtest preset
- 실시간 PAPER position/order ledger
- AI Model Registry, Risk/Audit, Runtime capability/Agent heartbeat
- 실제 Worker state가 DB에 없으면 RUNNING을 표시하지 않음
- 모바일/좁은 화면 responsive layout
- “자동매매” 대신 “자동 연구”, “실시간 PAPER 검증” 사용

## 10. DB 변경

Migration: `20260810_0001_autonomous_quant_lab`, additive `create_all` +
`schema_migrations` + SQLite `PRAGMA optimize`. 기존 table/column은 삭제하지 않았다.

| Table | 핵심 내용 | 주요 Constraint/Index |
|---|---|---|
| strategy_registry | immutable definition/version/score/status | key+version, definition hash unique, status index |
| model_registry | dataset/feature/target/metrics/artifact/status | key+version unique, status index |
| paper_accounts | initial/cash/realized/status | PK |
| paper_positions | virtual open position/high/low/cost/snapshot | account+market+symbol unique, status index |
| paper_orders | PAPER fill/cost/idempotency | idempotency unique, created index |
| paper_trade_outcomes | return/MFE/MAE/cost/reason/context | strategy+exit index |
| strategy_signals | action/probability/snapshot | dedupe unique, time index |
| backtest_runs/trades | assumptions/metrics/status/audit ledger | strategy/time, run index |
| daily_nav | cash/market value/NAV/exposure | run+date unique |
| dataset_versions | feature/horizon/quality/time range | version unique |
| research_results | Candidate/Gate/Sync results | status/time index |
| agent_states/job_runs | truthful heartbeat/progress/error | status/time index |
| sync_cursors | incremental cursor + retry queue | stream PK |
| research_cache_records | Local synced payload cache | stream+remote unique |
| audit_logs | live block/risk/registry events | time index |

## 11. 주요 수정 파일

- `backend/shared/runtime.py`: 세 Profile capability matrix
- `backend/shared/safety.py`: 영구 live tombstone
- `backend/shared/features/engine.py`: point-in-time shared feature
- `backend/shared/strategy_engine/evaluator.py`: Scanner/PAPER/Backtest strategy logic
- `backend/shared/risk/engine.py`: fail-closed limit checks
- `backend/shared/execution/paper.py`: PAPER fee/tax/slippage fill
- `backend/shared/backtest/*`: preset, event ledger, NAV, anomaly detector
- `backend/shared/repositories/*`: Strategy/Model/PAPER/Audit repository
- `backend/agents/*`: 12개 operational/research Agent
- `backend/workers/paper/worker.py`: 반복 PAPER cycle와 truthful heartbeat
- `backend/workers/research/*`: batch research, HTTPS sync, Local cache/retry
- `backend/workers/runtime.py`: Profile별 실제 APScheduler job
- `backend/app/infrastructure/database/models.py`: Registry/원장/연구/상태 schema
- `backend/app/infrastructure/database/migrations.py`: additive migration runner
- `backend/app/api/routes/lab.py`: Safety/Registry/PAPER/Backtest/Research/Sync API
- `backend/web/*`: 연구실 Web UI
- `backend/config/*`: runtime/risk/cost/research 설정
- `backend/deployments/*`: Profile별 environment template
- `backend/setup/start/stop/status.*`, `backend/scripts/*`: Windows/Linux launcher
- `scripts/build-release.ps1`: secret/data 제외 ZIP builder
- `backend/tests/test_lab_safety.py`: Profile/env/API live block
- `backend/tests/test_backtest_engine.py`: next bar/gap/intrabar/cost/capital/NAV
- `backend/tests/test_agent_pipeline.py`: Market→Outcome pipeline/fail closed
- `backend/tests/test_research_pipeline.py`: Dataset→Candidate/Sync failure
- `backend/tests/test_runtime_profiles.py`: capability/local-off isolation

기존 `backend/app/analysis`, Scanner API, 종목/일봉 API와 `mobile/`은 삭제하거나
대체하지 않았다.

## 12. 실행 방법

### HYBRID_CLOUD

AWS의 배포 소스에 이 코드가 배치됐다는 전제에서
`deployments/hybrid_cloud/runtime.env.example`을 `.env`로 복사하고 read-only market
adapter/DB/긴 `CLOUD_SYNC_TOKEN`을 설정한다. `RUNTIME_PROFILE=HYBRID_CLOUD`로
Uvicorn을 서비스화한다. 현재 AWS 실배포는 수행하지 않았다.

### HYBRID_RESEARCH

`futureco_stock_hybrid_research.zip` 압축 해제 → `.env.example` 복사 → HTTPS Cloud
URL/token 설정 → `setup.bat` → `start.bat`. 자세한 내용은 ZIP의
`README_HYBRID_RESEARCH.md`에 있다.

### STANDALONE_LOCAL

`futureco_stock_standalone_local.zip` 압축 해제 → `.env.example` 복사 →
`setup.bat` → `start.bat` → `http://127.0.0.1:8000/lab/`.

## 13. ZIP

- Hybrid Research: `.\release\futureco_stock_hybrid_research.zip`
- Standalone Local: `.\release\futureco_stock_standalone_local.zip`

최종 생성 크기는 Hybrid Research 117,480 bytes, Standalone Local 117,655 bytes다.
두 ZIP 모두 clean extraction, 필수 파일/비밀정보 scan, Profile별 Web/API 기동과
live-order 403 검증을 통과했다.
ZIP에는 `.env.example`만 들어가며 `.env`, DB, token, private/AWS/SSH key는 제외한다.

## 14. 상태 Matrix

| 기능 | HYBRID CLOUD | HYBRID RESEARCH | STANDALONE LOCAL |
|---|---|---|---|
| Web | IMPLEMENTED | PARTIAL | IMPLEMENTED |
| API | IMPLEMENTED | PARTIAL | IMPLEMENTED |
| DB | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Market Collector | PARTIAL | NOT_APPLICABLE | PARTIAL |
| Feature Engine | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Market Agent | PARTIAL | NOT_APPLICABLE | PARTIAL |
| Scanner Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Strategy Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Paper Execution | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Automatic Paper Worker | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Risk Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| Outcome Agent | IMPLEMENTED | NOT_APPLICABLE | IMPLEMENTED |
| AI Inference | PARTIAL | NOT_APPLICABLE | PARTIAL |
| Dataset Agent | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| AI Training | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Backtest | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Walk Forward | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Optimizer | NOT_APPLICABLE | PARTIAL | PARTIAL |
| Research Supervisor | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| Model Registry | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Strategy Registry | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Audit Log | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Live Trading Block | IMPLEMENTED | IMPLEMENTED | IMPLEMENTED |
| Windows Setup Script | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |
| ZIP Package | NOT_APPLICABLE | IMPLEMENTED | IMPLEMENTED |

## 15. 명시적 미완성/외부 의존

- **PARTIAL** Toss 실제 시세 adapter: 공식 endpoint/schema 계약이 Local 소스에 없음
- **PARTIAL** AI inference: 모델 학습/Registry와 Strategy filter는 있으나 운영 Worker의
  artifact loading/probability 계산 연결은 아직 없음
- **PARTIAL** Market Agent: algorithm/test는 있으나 운영 benchmark feed 연결 없음
- **PARTIAL** Optimizer: stop/take/holding grid 구현, 전체 condition parameter search 미구현
- **PARTIAL** Hybrid candidate import: 인증 증분 수신/queue는 구현, artifact 자동 병합은 승인 전 차단
- **PARTIAL** Paper Outcome의 Dataset 직접 join feature
- **NOT_IMPLEMENTED** 정확한 거래소 공휴일/과거 universe/delisting/corporate action 원장
- **NOT_IMPLEMENTED** 다중 통화 FX NAV와 미국 세부 regulatory fee
- **NOT_IMPLEMENTED** 실제 AWS 배포/기존 배포 코드 merge

이 항목들은 UI만 만들어 IMPLEMENTED로 표시하지 않았다.
