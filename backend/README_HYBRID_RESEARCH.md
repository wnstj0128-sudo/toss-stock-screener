# FutureCo Stock — HYBRID_RESEARCH

이 ZIP은 AWS 운영 Runtime과 별도로 두는 Windows 연구 PC용이다. 실거래 기능은
포함하지 않으며, Cloud에서 시세·PAPER Outcome·Registry 메타데이터를 증분 동기화해
로컬 SQLite Research Cache에서 Dataset, Training, Backtest, Walk-Forward, Optimizer를
실행한다. PC가 꺼져도 AWS의 Scanner/PAPER 운영은 영향을 받지 않는다.

## 요구사항

- Windows 10/11 64-bit
- Python 3.11 이상(검증 범위 3.11~3.14, `py -3.11` 우선)
- 최초 패키지 설치와 Cloud Sync를 위한 인터넷 연결
- Node.js와 Docker는 필요하지 않음

## 설치와 실행

1. ZIP을 영문 경로에 압축 해제한다.
2. `.env.example`을 `.env`로 복사한다.
3. `.env`에서 `CLOUD_API_URL=https://...`와 `CLOUD_SYNC_TOKEN`을 설정한다.
   `LAB_ADMIN_TOKEN`은 Cloud 운영 서버에서만 필요하므로 연구 PC에서는 비워 둔다.
4. `setup.bat`을 한 번 실행한다.
5. `start.bat`을 실행한다. 연구 PC의 로컬 제어/상태 확인용 주소는
   `http://127.0.0.1:8000/lab/`이다.
6. `status.bat`으로 상태를 확인하고 `stop.bat`으로 종료한다.

`CLOUD_API_URL`은 HTTPS만 허용한다. Token은 화면이나 로그에 출력되지 않는다.
연결이 끊기면 upload 결과는 `sync_cursors.pending_payloads`에 보존되고, 15분 간격
Worker가 재연결을 시도한다. 기존 Local Cache와 연구 기능은 계속 사용할 수 있다.

## 실행 기능

- ON: Incremental Cloud Sync, Local Research Cache, Dataset, AI Training,
  Backtest, Walk-Forward, Optimizer, Research Supervisor, Registry/Audit
- 보조: localhost 전용 Web/API 제어면(Cloud 운영 API 역할은 아님)
- OFF: Market Collector, Risk/PAPER Execution, 실시간 포지션 운영
- 영구 OFF: 실제 주문, 실제 Broker adapter, 실제 계좌 입력

자동 연구는 거래 1건마다 실행되지 않는다. 기본 18:10 배치이며
`RESEARCH_SCHEDULE_HOUR`로 조정한다. 수동으로는 API `POST /api/v1/lab/research/run`
또는 Web의 **자동 연구** 화면에서 실행한다.

## 실제 데이터 설정

AWS 측 `HYBRID_CLOUD`가 읽기 전용 시장 공급자를 통해 데이터를 적재해야 한다.
현재 공개 저장소의 `TossMarketDataProvider`에는 공식 endpoint/schema 계약 매핑이
없으므로, 이 상태의 `mock` 데이터는 UI와 엔진 검증용이지 투자 연구 결과가 아니다.

`.env`, DB, token, key를 ZIP이나 Git에 다시 넣지 않는다.
