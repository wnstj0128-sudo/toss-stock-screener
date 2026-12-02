import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/core/formatters/market_formatters.dart';

void main() {
  test('한국 주식 가격에 천 단위 구분자를 표시한다', () {
    expect(formatMarketPrice(1422000, 'KRW'), '1,422,000원');
    expect(formatMarketPrice(215000, 'KRW'), '215,000원');
  });

  test('미국 주식 가격은 달러 소수 둘째 자리로 표시한다', () {
    expect(formatMarketPrice(187.5, 'USD'), r'$187.50');
  });
}
