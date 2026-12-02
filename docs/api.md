# API

기본 URL은 `http://127.0.0.1:8000/api/v1`이다. Swagger UI는 `/docs`, OpenAPI JSON은 `/openapi.json`에서 확인한다.

## 공통 오류

```json
{"code":"INSTRUMENT_NOT_FOUND","message":"종목을 찾을 수 없습니다","details":null}
```

## 엔드포인트

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 서버, 공급자, 시장별 종목 수, 교차 수 |
| GET | `/instruments` | market/exchange/query/instrument_type/page/page_size 필터 |
| GET | `/stocks/{market}/{symbol}` | 종목·최신 시세·지표 |
| GET | `/stocks/{market}/{symbol}/candles` | 일봉·MA5/20/60/120·신호 마커 |
| GET | `/screener/ma-cross` | 이동평균 교차 간편 검색 |
| POST | `/screener/run` | 타입 기반 사용자 조건검색 |
| GET/POST | `/saved-screeners` | 목록/저장 |
| GET/PUT/DELETE | `/saved-screeners/{id}` | 조회/수정/삭제 |
| POST | `/saved-screeners/{id}/clone` | 복제 |
| POST | `/saved-screeners/{id}/run` | 실행하고 이력 저장 |
| GET | `/saved-screeners/{id}/runs/latest` | 최근 실행 스냅샷 |
| GET | `/settings` | 비밀값을 제외한 서버 설정 상태 |
| POST | `/dev/seed` | local/development/test 전용 초기화 |

## MA 교차 검색

```http
GET /api/v1/screener/ma-cross?market=KR&short_window=5&long_windows=20,60,120&direction=up&confirmed_only=true&min_volume_ratio=1.5&page=1&page_size=30
```

한 종목이 복수 장기선을 같은 날 돌파하면 `signals` 배열에 모두 반환한다.

## 사용자 조건검색

```json
{
  "markets": ["KR"],
  "logic": "AND",
  "conditions": [
    {"type":"ma_cross","params":{"short_window":5,"long_windows":[20,60,120],"direction":"up","confirmed_only":true}},
    {"type":"volume_ratio","params":{"window":20,"operator":">=","value":1.5}},
    {"type":"market_cap","params":{"operator":">=","value":100000000000}}
  ],
  "groups": [],
  "sort": {"field":"volume_ratio_20","direction":"desc"},
  "page": 1,
  "page_size": 30
}
```

지원 연산자는 `==`, `!=`, `>`, `>=`, `<`, `<=`, `between`, `contains`다. 잘못된 조건은 `INVALID_SCREENER_CONDITION`으로 응답한다.
