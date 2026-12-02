import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';

void main() {
  test('조건 JSON을 타입과 파라미터로 직렬화한다', () {
    const condition = ScreenerCondition(
      type: ConditionType.maCross,
      params: {'short_window': 5, 'long_window': 20, 'direction': 'up'},
    );
    final json = const ScreenerRequest(
      markets: ['KR'],
      conditions: [condition],
    ).toJson();
    expect(json['logic'], 'AND');
    expect((json['conditions'] as List).first['type'], 'ma_cross');
  });

  test('API 응답을 종목명 중심 결과 모델로 파싱한다', () {
    final result = ScreenerResult.fromJson({
      'items': [
        {
          'market': 'KR',
          'exchange': 'KOSPI',
          'symbol': '900000',
          'name': '한빛전자',
          'currency': 'KRW',
          'sector': '반도체',
          'current_price': 120.0,
          'change_pct': 2.3,
          'market_cap': 100000000000,
          'volume_ratio_20': 1.8,
          'signals': [
            {
              'short_window': 5,
              'long_window': 20,
              'direction': 'up',
              'current_short_value': 110.0,
              'current_long_value': 108.0,
              'distance_pct': 1.85,
              'volume_ratio_20': 1.8,
              'is_confirmed': true,
              'type': 'ma_cross',
              'label': '5→20 상향 돌파',
              'signal_date': '2026-07-20',
            },
          ],
          'sparkline': [
            {'date': '2026-07-20', 'close': 120.0},
          ],
          'data_date': '2026-07-20',
          'is_final': true,
        },
      ],
      'total_unique_instruments': 1,
      'total_signals': 1,
      'page': 1,
      'page_size': 30,
      'has_next': false,
      'applied_filters': {},
      'generated_at': '2026-07-29T18:00:00+09:00',
    });
    expect(result.items.single.name, '한빛전자');
    expect(result.items.single.signals.single.longWindow, 20);
    expect(result.totalUniqueInstruments, 1);
    expect(result.totalSignals, 1);
  });

  test('페이지 병합은 market exchange symbol 복합키로 중복을 제거한다', () {
    const item = ScreenerResultItem(
      market: 'KR',
      exchange: 'KOSPI',
      symbol: '005930',
      name: '삼성전자',
      currency: 'KRW',
      currentPrice: 84200,
      changePct: 1,
      marketCap: null,
      volumeRatio20: null,
      signals: [],
      sparkline: [],
    );
    const first = ScreenerResult(
      items: [item],
      totalUniqueInstruments: 1,
      totalSignals: 1,
      page: 1,
      pageSize: 30,
      hasNext: true,
    );
    const second = ScreenerResult(
      items: [item],
      totalUniqueInstruments: 1,
      totalSignals: 1,
      page: 2,
      pageSize: 30,
      hasNext: false,
    );
    expect(first.append(second).items, hasLength(1));
  });

  test('범용 이동평균 조건과 OR 조합을 API 스키마로 직렬화한다', () {
    const request = ScreenerRequest(
      markets: ['KR'],
      logic: 'OR',
      conditions: [
        ScreenerCondition(
          type: ConditionType.maCompare,
          params: {
            'left_period': 60,
            'operator': 'cross_below',
            'right_period': 200,
            'confirmed_only': true,
          },
        ),
      ],
    );
    final json = request.toJson();
    expect(json['logic'], 'OR');
    expect((json['conditions'] as List).single['type'], 'ma_compare');
    expect(
      ((json['conditions'] as List).single['params'] as Map)['right_period'],
      200,
    );
  });
}
