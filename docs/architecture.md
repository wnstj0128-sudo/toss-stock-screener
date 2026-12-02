# 아키텍처

## 목표

개인 Windows PC에서 FastAPI와 SQLite를 실행하고 Android 앱은 REST API만 호출한다. 토스증권 자격 증명은 모바일로 전달하지 않는다. 주문 기능은 경계 자체를 비활성화한다.

```text
Flutter Android
  └─ Dio / Riverpod
       └─ HTTP http://10.0.2.2:8000/api/v1
            └─ FastAPI routes
                 ├─ ScreenerService → ConditionRegistry → 수식 기반 지표
                 ├─ SQLAlchemy repositories → SQLite
                 └─ MarketDataProvider
                      ├─ MockMarketDataProvider (현재 동작)
                      └─ TossMarketDataProvider (공식 명세 매핑 대기)
```

## 책임 경계

- `mobile/features`: 화면, 상태, API 응답 모델. 조건을 평가하지 않는다.
- `backend/app/api`: HTTP 검증과 응답 형식.
- `domain/services`: 조건검색 유스케이스와 페이지네이션.
- `analysis`: 이동평균, RSI, MACD, 볼린저밴드 등 결정론적 수치 계산.
- `analysis/condition_engine`: 조건 타입별 Strategy와 Registry.
- `infrastructure/database`: SQLAlchemy 모델, 세션, seed.
- `infrastructure/providers`: 외부 시장 데이터 공급자 경계.
- `ai`: 추후 Hugging Face 구현으로 교체할 수 있는 텍스트 AI 인터페이스. 가격·지표 계산과 분리된다.

## 보안

키는 백엔드 프로세스 환경변수에서만 읽는다. 액세스 토큰 저장소는 프로세스 메모리 객체이며 파일/DB 컬럼이 없다. 로그 필터는 Authorization, client secret, access token을 마스킹한다. CORS `*`는 로컬 개발 편의를 위한 설정이며 외부 배포 전 허용 origin을 제한해야 한다.

## 확장 지점

`ConditionGroup.groups`는 중첩 AND/OR 그룹을 담을 수 있다. MVP UI는 AND만 생성하지만 API 모델과 Registry는 OR 평가를 지원한다. 공급자와 AI 구현은 추상 인터페이스 뒤에 있다.
