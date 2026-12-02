# 조건 엔진

## 타입 모델

- `ConditionType`: 조건의 안정적인 wire value.
- `ComparisonOperator`: 비교 연산자 enum.
- `ConditionDefinition`: 타입과 params.
- `ConditionGroup`: AND/OR, 조건, 자식 그룹.
- `ScreenerRequest`: 시장·조건·정렬·페이지.
- `ScreenerResult`: 종목명 중심 카드 데이터와 복수 신호.

문자열 if/else 체인 대신 `ConditionRegistry`가 타입을 Strategy 객체에 연결한다. 새 조건은 Strategy를 작성하고 `build_registry()`에 등록한다.

## MA 교차 공식

상향 돌파:

```text
previous(MA5) <= previous(MA long)
AND current(MA5) > current(MA long)
```

하향 돌파는 부등호를 반대로 적용한다. 단순히 현재 MA5가 위/아래인 상태는 신호가 아니다. 검사에는 `max(short_window, long_window) + 1`개 일봉이 필요하므로 MA120은 최소 121개가 필요하다.

```text
distance_pct = (current_short - current_long) / current_long * 100
volume_ratio_20 = current_volume / current_volume_ma20
```

MVP seed 일봉은 모두 마감 데이터이므로 `is_confirmed=true`다. 실제 장중 봉을 공급할 때 `DailyBar.is_final=false`로 저장하면 예상 신호로 반환한다.

## 현재 Registry 구현

MA 교차, 종가/이동평균 위치, 이동평균 정·역배열, 현재가, 등락률, 거래량, 거래대금, 5/20일 거래량 배수, 거래량 급증, RSI 범위, 시가총액, 이름/심볼/거래소/섹터/테마/종목유형, PER/PBR/ROE/매출성장/영업이익률/부채비율/배당수익률을 평가한다. 재무값은 현재 mock이다.

MACD/신고가·신저가/볼린저 이벤트와 52주 거리 조건의 타입 및 화면 확장은 roadmap에 남아 있다.
