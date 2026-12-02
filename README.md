# FutureCo Stock — Autonomous Quant Research Lab

기존 국내·미국 주식 조건검색 Android 앱과 FastAPI를 보존하면서, 동일 조건 엔진을 Strategy, 이벤트 기반 Backtest, Walk-Forward, 자동 PAPER 검증과 Batch AI 연구가 공유하도록 확장한 연구 시스템이다. `HYBRID_CLOUD`, `HYBRID_RESEARCH`, `STANDALONE_LOCAL` 세 Runtime Profile을 한 코드베이스로 제공한다. **실제 증권사 주문은 영구 차단**되어 있다.

새 Web 연구실은 Backend 실행 후 `http://127.0.0.1:8000/lab/`에서 연다. 다른 Windows PC용 배포 ZIP은 `scripts/build-release.ps1`로 만든다. 자세한 구현·감사 결과는 [docs/FUTURECO_IMPLEMENTATION_REPORT.md](docs/FUTURECO_IMPLEMENTATION_REPORT.md)를 참고한다.

## 주요 기능

- 한국 Mock 20종목 + 미국 Mock 20종목, 종목당 150영업일
- MA5/20/60/120, 거래량 평균, RSI14, MACD, Bollinger 계산
- 전일/당일 값을 비교하는 MA 상향·하향 교차와 복수 교차 신호
- Registry/Strategy 기반 사용자 조건검색, 정렬, 페이지네이션
- 저장검색 CRUD·복제·즉시 실행·즐겨찾기 필드·기본 템플릿 7개
- 종목 상세 일봉/MA/거래량/신호·현재가 API
- 고유 종목 수와 복수 신호 수를 분리한 검색 응답 및 복합키 중복 제거
- 공통 조건 엔진 JSON으로 실행되는 빠른 검색 프리셋 14개(벤치마크 부재 1개 비활성)
- Material 3, Riverpod, Dio, go_router 기반 모바일 UI
- 프로젝트 내 CustomPainter 금융 차트(OHLC 캔들, 거래량, MA, 핀치 줌, 이동, Crosshair)
- 홈 상태, 조건 빌더, 결과 카드, 저장검색, 종목 차트, 설정, 다크 모드
- 교체 가능한 Mock/Toss 공급자와 RuleBased AI 인터페이스
- 일관된 한국어 오류와 로그 비밀값 마스킹

## 기술 스택

- Mobile: Flutter, Dart, Material 3, Riverpod, Dio, go_router, Equatable, json_annotation/json_serializable, flutter_secure_storage, fl_chart(결과 미니 차트)
- Backend: Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2, Pydantic 2, SQLite, pandas, numpy, httpx, python-dotenv, APScheduler
- Quality: pytest, Ruff, mypy, flutter analyze, flutter_test

공식 Flutter 문서는 2026-05 기준 Flutter 3.44를 반영한다. 프로젝트의 Dart 범위는 `>=3.5.0 <4.0.0`로 두어 최신 stable에서 해석되도록 했다.

## 전체 아키텍처

```text
Android Flutter app
  └─ REST /api/v1
       └─ Local FastAPI
            ├─ ScreenerService + ConditionRegistry
            ├─ pandas/numpy formula indicators
            ├─ SQLAlchemy → SQLite
            └─ MarketDataProvider
                 ├─ Mock (동작)
                 └─ Toss (공식 endpoint 매핑 TODO)
```

모바일은 토스 키를 알지 못한다. 키와 token은 백엔드 경계에만 있고 token은 메모리에만 둔다. 자세한 책임은 [docs/architecture.md](docs/architecture.md)를 참고한다.

## 폴더 구조

```text
toss-stock-screener/
├─ mobile/                 Flutter Android 앱
├─ backend/
│  ├─ app/api/             FastAPI routes
│  ├─ app/analysis/        지표와 조건 엔진
│  ├─ app/domain/          schema/service
│  ├─ app/infrastructure/  SQLite/provider
│  ├─ app/ai/              AI 교체 경계
│  ├─ data/                로컬 DB(커밋 제외)
│  └─ tests/
├─ docs/
├─ scripts/
├─ .env.example
└─ README.md
```

## 설치 전 요구사항

- Windows 10/11 PowerShell
- Git
- Python 3.11 이상
- Flutter stable와 포함된 Dart
- Android Studio 또는 Android SDK, emulator, ADB
- JDK 17 이상(최근 Android Studio에 포함)

확인:

```powershell
git --version
python --version
flutter --version
dart --version
adb version
flutter doctor -v
```

Flutter가 없다면 다음은 Git 기반 설치 예다. 새 PowerShell을 다시 열어 PATH를 반영한다.

```powershell
New-Item -ItemType Directory -Path C:\src -Force
git clone https://github.com/flutter/flutter.git -b stable C:\src\flutter
$oldPath = [Environment]::GetEnvironmentVariable('Path', 'User')
[Environment]::SetEnvironmentVariable('Path', "$oldPath;C:\src\flutter\bin", 'User')
```

Android Studio 설치 후 SDK Manager에서 Android SDK Platform, Build-Tools, Command-line Tools, Emulator를 설치하고:

```powershell
flutter doctor --android-licenses
flutter doctor -v
```

## Windows 최초 설정

```powershell
# Run from the repository root
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
```

`setup.ps1`은 기존 `.env`를 덮어쓰지 않는다. backend 가상환경과 패키지를 만들고, 빈 비밀값의 example을 복사하고, 데이터 폴더와 Mock DB를 만들며, Flutter가 있으면 Android wrapper와 패키지를 준비한다.

수동 명령:

```powershell
cd .\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m app.infrastructure.database.seed
```

## Mock 모드 실행

터미널 1:

```powershell
# Run from the repository root
.\scripts\run-backend.ps1
```

브라우저나 PowerShell에서 확인:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/screener/ma-cross?long_windows=20,60,120&direction=up'
```

터미널 2:

```powershell
# Run from the repository root
.\scripts\run-mobile.ps1
```

Mock 재생성:

```powershell
.\scripts\seed-data.ps1
```

또는 서버 실행 중 local 환경에서 `POST /api/v1/dev/seed`를 호출한다. Seed는 개발 DB 내용을 재생성한다.

## Android 연결

Android emulator에서 PC의 localhost는 `10.0.2.2`이므로 앱 기본값은 다음이다.

```text
http://10.0.2.2:8000/api/v1
```

API 주소는 일반 사용자 화면에서 입력하거나 노출하지 않는다. 빌드 시 한 곳의 `API_BASE_URL`만 주입한다.

실제 휴대폰은 PC와 같은 Wi-Fi에 연결하고 서버를 모든 interface로 실행한다.

```powershell
ipconfig
.\scripts\run-backend.ps1 -ListenAll
```

실제 휴대폰 실행 예:

```powershell
cd .\mobile
flutter run --dart-define=API_BASE_URL=http://<PC의-IPv4>:8000/api/v1
```

Windows Defender 방화벽에서 Python/포트 8000 인바운드를 **개인 네트워크에만** 허용한다. 공용 네트워크나 인터넷에 이 개발 서버를 노출하지 않는다.

## 조건검색 사용

1. 시장에서 한국/미국/전체를 선택한다.
2. 기본 템플릿 또는 `조건 추가` bottom sheet를 연다.
3. MA 교차, 거래량 배수, 시가총액, 종가/MA 위치 등을 추가한다.
4. 자연어 요약을 확인하고 검색을 실행한다.
5. 결과를 거래량 배수, 등락률, 시가총액, 이격도, 이름으로 정렬한다.
6. 카드를 누르면 MA5/20/60/120, 거래량, 교차 마커가 있는 상세 화면으로 이동한다.

조건은 현재 UI에서 AND로 생성된다. API 모델은 중첩 OR 그룹을 이미 지원한다. MA 상향 교차는 `전일 MA5 <= 전일 장기 MA AND 당일 MA5 > 당일 장기 MA`이고, 이미 이전부터 위에 있던 종목은 제외한다.

## 환경변수

| 변수 | 기본값/설명 |
|---|---|
| `APP_ENV` | `local`; dev seed 노출 제어 |
| `DATABASE_URL` | `sqlite:///./data/stock_screener.db` |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` |
| `MARKET_DATA_PROVIDER` | `mock` 또는 `toss` |
| `RUNTIME_PROFILE` | `HYBRID_CLOUD`, `HYBRID_RESEARCH`, `STANDALONE_LOCAL` |
| `AUTO_START_WORKERS` | Runtime capability에 맞는 실제 Worker 시작 여부 |
| `TOSS_API_BASE_URL` | 공식 문서 매핑 후 설정 |
| `TOSSINVEST_CLIENT_ID` | 백엔드 전용, 커밋 금지 |
| `TOSSINVEST_CLIENT_SECRET` | 백엔드 전용, 커밋 금지 |
| `CLOUD_API_URL` / `CLOUD_SYNC_TOKEN` | Hybrid 연구 PC의 HTTPS 증분 동기화 |

`.env`는 Git에서 제외된다. example의 비밀값은 비어 있다.

## Toss 모드

공식 가이드는 `https://developers.tossinvest.com/docs`다. WTS 설정 > Open API에서 자격 증명을 발급받는 절차가 안내되어 있다. 하지만 이 저장소의 `TossMarketDataProvider`에는 개별 공식 endpoint/schema가 아직 매핑되지 않았다. 허구의 요청을 피하기 위해 Toss 모드는 의도적으로 501을 반환한다.

```powershell
notepad .\backend\.env
```

필요 값을 채운 뒤 [docs/toss-api-integration.md](docs/toss-api-integration.md)의 TODO를 구현하고 계약 테스트를 통과시켜야 한다. 주문 API는 추가하지 않는다.

## 테스트

```powershell
# Run from the repository root
.\scripts\test-backend.ps1
.\scripts\test-mobile.ps1
```

백엔드는 MA20/60/120 상향 교차, 기존 상위 상태 제외, 복수 교차, 부족 데이터, 하향 교차, 거래량 비율, AND 검색, 페이지네이션, 저장검색 CRUD/복제/실행, 로그 마스킹을 검증한다.

Flutter는 조건 상태 초기화, 페이지 복합키 병합, API 고유 종목·신호 수 파싱, 핵심 프리셋 6개, URL 비노출, 빈 결과, 캔들 병합, Crosshair/OHLC Tooltip, 줌 유지, polling 정리를 검증한다.

## 문제 해결

- `환경변수가 설정되지 않았습니다`: Toss 모드 자격 증명이 비어 있다. Mock은 `MARKET_DATA_PROVIDER=mock`으로 되돌린다.
- 앱에서 서버 연결 실패: backend 실행 여부, `--dart-define=API_BASE_URL=...` 값, emulator의 `10.0.2.2`, 방화벽을 확인한다. 주소는 앱 화면이 아니라 실행 설정에서만 바꾼다.
- `flutter`/`adb`를 찾지 못함: SDK 설치 후 새 PowerShell을 열고 `flutter doctor -v`를 실행한다.
- PowerShell script 차단: 현재 창에서 `Set-ExecutionPolicy -Scope Process Bypass`를 실행한다.
- DB를 초기화하려면 서버를 중지하고 `scripts\seed-data.ps1`을 실행한다.
- Android wrapper가 없으면 mobile에서 다음을 실행한다.

```powershell
cd .\mobile
flutter create --platforms=android --org com.example --project-name toss_stock_screener .
flutter pub get
```

## API 키 보안

- 키를 Flutter, Dart define, 소스, README 실값, 로그에 넣지 않는다.
- `.env`와 DB 파일을 커밋하지 않는다.
- access token은 `MemoryTokenStore` 밖으로 저장하지 않는다.
- 오류 보고 전 로그에서 Authorization/secret/token을 재확인한다.
- 이 앱은 주문 실행을 하지 않는다.

## 현재 제한사항

- Toss 실제 endpoint/schema adapter 미구현; 현재 40종목 데이터는 개발 검증용 seed이며 실제 시세로 표시하지 않는다.
- 현재 원본 저장소에는 Flutter 앱과 FastAPI만 있고 별도 웹 프런트엔드 디렉터리가 없다.
- 현재 캔들 저장 구조는 일봉만 지원한다. 분봉은 가짜로 생성하지 않고 UI에도 제공하지 않는다.
- 조건 builder UI는 핵심 조건 일부만 노출하며 OR 그룹 편집 UI가 없다.
- 상대강도 프리셋은 시장·업종 벤치마크 시계열이 없어 비활성화되어 있다.
- 관심종목은 DB 모델과 빈 화면만 있고 CRUD가 없다.
- 재무는 Mock, 뉴스·공시는 준비 중이다.
- saved screener 수정 UI와 최근 run item 상세 API는 후속이다.

## 향후 우선순위

1. Flutter 3.44/Android 환경에서 analyze/test/emulator smoke test
2. 나머지 기술·가격·종목 토글 조건과 OR builder
3. 공식 Toss market-data endpoint/schema mapping
4. 증분 적재와 데이터 품질/휴장일/조정주가 처리
5. 관심종목과 최근 결과 상세
6. Hugging Face 텍스트 모델 adapter

상세 일정은 [docs/roadmap.md](docs/roadmap.md)에 있다.
