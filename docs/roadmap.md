# 로드맵

## P0 — 환경 검증

- Flutter 3.44 SDK, Android SDK/ADB 설치 후 `flutter create`로 wrapper 보완
- `flutter pub get`, `flutter analyze`, `flutter test`, 에뮬레이터 smoke test
- 실제 작은 화면/큰 글꼴/다크 모드 시각 점검

## P1 — 조건검색 완성도

- MACD 골든/데드, 신고가/신저가, Bollinger 돌파 Strategy와 UI
- N일 수익률, 52주 고저 거리, 전일 거래량 배수
- ETF/우선주/SPAC/거래정지 토글
- 중첩 OR 그룹 UI와 조건 값 편집기
- 무한 스크롤 및 서버 정렬 whitelist

## P2 — 데이터

- 공식 Toss endpoint/schema 매핑과 계약 테스트
- 증분 일봉 적재, 거래일 캘린더, split/dividend 조정
- 스케줄러 재시도·rate limit·데이터 품질 관측
- 재무/뉴스/공시 공급자

## P3 — 사용자 기능

- 관심종목 CRUD API/UI
- 최근 실행 결과 상세·비교·알림
- saved screener 편집 화면과 즐겨찾기 토글
- 캔들 차트 확대/축소와 교차 마커 상호작용

## P4 — AI

Colab에서 학습한 Hugging Face 모델을 `NewsClassifier`, `FilingSummarizer`, `SentimentAnalyzer`, `ThemeClassifier` 구현으로 연결한다. 숫자 지표는 계속 코드로 계산한다.
