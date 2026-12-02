# FutureCo Stock — STANDALONE_LOCAL

AWS 없이 Windows PC 한 대에서 Web, API, SQLite, Scanner, Strategy, Risk,
자동 PAPER Worker, Outcome, AI Training, Backtest, Walk-Forward, Optimizer와
Research Supervisor를 실행하는 독립 패키지다. 실제 증권사 주문은 모든 경로에서
영구 차단되어 있다.

## 요구사항

- Windows 10/11 64-bit
- Python 3.11 이상(검증 범위 3.11~3.14, `py -3.11` 우선)
- 최초 Python package 설치를 위한 인터넷 연결
- Node.js, Docker, 별도 DB 서버는 필요하지 않음

## 5단계 실행

1. ZIP을 영문 경로에 압축 해제한다.
2. `.env.example`을 `.env`로 복사한다.
3. 처음에는 `MARKET_DATA_PROVIDER=mock`을 유지한다. 실제 시세 adapter를 공식
   계약에 맞게 구현한 뒤에만 `toss`로 바꾼다.
4. `setup.bat`을 실행한다.
5. `start.bat`을 실행하고 `http://127.0.0.1:8000/lab/`을 연다.

상태는 `status.bat`, 종료는 `stop.bat`이다. 데이터는
`data/futureco_standalone.db`에 저장된다.

## 화면 사용 순서

1. **조건 검색 · 전략**에서 Scanner 조건을 Strategy Version으로 저장한다.
2. **백테스트**에서 기본 1M 또는 3M/6M/1Y/ALL을 실행한다.
3. **자동 연구**에서 Dataset → Training → Walk-Forward → Cost Stress Gate를 실행한다.
4. `PAPER_CANDIDATE`만 승인 API를 통해 `PAPER_ACTIVE`로 전환한다.
5. **실시간 모의검증**에서 Worker, Signal, Position, 가상 체결, Outcome을 확인한다.

Worker는 `AUTO_START_WORKERS=true`일 때 시작한다. 장이 닫혔거나 시세가 오래되면
신규 PAPER 진입을 차단한다. UI의 상태는 `agent_states` heartbeat를 그대로 보여주며,
실제 Worker가 없을 때 RUNNING을 표시하지 않는다.

## 환경변수

- `DATABASE_URL`: Local SQLite 경로
- `RUNTIME_PROFILE`: `STANDALONE_LOCAL` 유지
- `PAPER_WORKER_INTERVAL_SECONDS`: 기본 60초
- `RESEARCH_SCHEDULE_HOUR`: 기본 18시
- `TOSSINVEST_CLIENT_ID`, `TOSSINVEST_CLIENT_SECRET`: 시세 조회 전용 자격 증명
- `CLOUD_*`: Standalone에서는 비워 둠

`LIVE_TRADING`, `ENABLE_ORDER_API` 같은 값은 읽지 않는다. 값을 임의로 넣어도
실거래는 활성화되지 않는다. 실제 계좌번호 설정도 존재하지 않는다.

## 중요한 데이터 제한

동봉 Mock seed는 엔진과 UI 테스트용이다. 공개 저장소의 Toss provider는 공식
endpoint/schema adapter가 아직 미구현이라 `toss` 모드는 501을 반환한다. 실제 시장
연구를 하려면 공식 읽기 전용 계약을 구현하고 수정주가·상장폐지·거래달력 품질
검증을 먼저 통과해야 한다.
