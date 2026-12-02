# 토스증권 Open API 연동

## 확인된 공식 정보

2026-07-20 기준 공식 가이드가 `https://developers.tossinvest.com/docs`에 공개되어 있다. 공식 안내에는 WTS의 설정 > Open API에서 `client_id`, `client_secret`을 발급하는 절차와 기능별 API 분류, Rate Limits Group 안내가 있다. 서비스 소개는 `https://home.tossinvest.com/en/open-api`다.

## 이 저장소에서 아직 매핑하지 않은 정보

이 MVP는 공식 문서의 개별 인증·종목·일봉·현재가 endpoint, request/response schema, pagination, 심볼 규칙을 코드에 아직 옮기지 않았다. 따라서 `TossMarketDataProvider`는 실제 HTTP 요청을 만들지 않고 명시적 `501 MARKET_DATA_PROVIDER_ERROR`를 반환한다. 확인하지 않은 URL이나 필드를 추측해 넣지 않았다.

## 필요한 환경변수

```env
MARKET_DATA_PROVIDER=toss
TOSSINVEST_CLIENT_ID=
TOSSINVEST_CLIENT_SECRET=
TOSSINVEST_ACCOUNT=
TOSS_API_BASE_URL=
```

키가 빠지면 값이나 키 이름별 상태를 노출하지 않고 `환경변수가 설정되지 않았습니다`만 반환한다. 모바일에는 이 값들을 절대 넣지 않는다.

## 구현 TODO

1. 사용자가 접근 가능한 공식 문서 버전과 계정 권한을 확인한다.
2. 공식 인증 요청/응답을 구현하고 받은 token은 `MemoryTokenStore`에만 둔다.
3. 공식 종목 목록을 내부 `Instrument`로 매핑한다.
4. 공식 일봉의 조정주가·시간대·휴장일·pagination 정책을 매핑한다.
5. 공식 현재가 필드와 장중/마감 여부를 매핑한다.
6. Rate Limits Group별 httpx 제한, backoff, 재시도를 추가한다.
7. 계약 테스트와 민감정보 로그 테스트를 통과시킨다.

## 전환 절차

`.env`를 채우고 `MARKET_DATA_PROVIDER=toss`로 바꾼 뒤 서버를 재시작한다. 단, 위 TODO 구현 전에는 의도적으로 동작하지 않는다. 주문 API는 이 프로젝트 범위 밖이며 `ENABLE_ORDER_API` 값과 무관하게 항상 비활성이다.
