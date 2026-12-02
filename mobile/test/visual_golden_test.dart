import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/app/theme.dart';
import 'package:toss_stock_screener/features/home/presentation/home_screen.dart';
import 'package:toss_stock_screener/features/screener/data/screener_repository.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';
import 'package:toss_stock_screener/features/stock_detail/presentation/interactive_candlestick_chart.dart';
import 'package:toss_stock_screener/features/watchlist/data/market_discovery_repository.dart';

const _visualDiscovery = MarketDiscovery(
  market: 'KR',
  themes: [
    MarketThemeSummary(
      name: 'AI',
      instrumentCount: 5,
      totalTradingValue: 2000000000,
      averageChangePct: 1.8,
    ),
    MarketThemeSummary(
      name: '로봇',
      instrumentCount: 3,
      totalTradingValue: 1500000000,
      averageChangePct: -0.4,
    ),
  ],
  attentionItems: [
    InstrumentSummary(
      market: 'KR',
      exchange: 'KOSPI',
      symbol: '005930',
      name: '삼성전자',
      currency: 'KRW',
      theme: 'AI',
      lastPrice: 84200,
      changePct: 2.31,
    ),
    InstrumentSummary(
      market: 'KR',
      exchange: 'KOSPI',
      symbol: '000660',
      name: 'SK하이닉스',
      currency: 'KRW',
      theme: 'AI',
      lastPrice: 191500,
      changePct: -0.72,
    ),
  ],
  methodology: '최근 거래일 거래대금 기준 · 사용자 조회 수 아님',
  dataStatus: 'DEVELOPMENT',
);

class _VisualRepository implements ScreenerRepositoryBase {
  const _VisualRepository();

  @override
  Future<List<ConditionCatalogItem>> fetchConditionCatalog() async => [];

  @override
  Future<List<ScreenerPreset>> fetchPresets() async {
    const names = [
      ('trend', '추세 돌파', '주요 이동평균선을 오늘 상향 돌파'),
      ('rebound', '눌림목', '상승 추세의 지지선 부근 조정'),
      ('breakout', '박스권 돌파', '좁은 가격 범위를 거래량과 돌파'),
      ('volume', '거래량 급증', '20일 평균보다 거래가 크게 증가'),
      ('breakout', '신고가 돌파', '최근 고점을 종가로 돌파'),
      ('rebound', '과매도 반등', 'RSI 과매도 구간에서 재상승'),
    ];
    return [
      for (var index = 0; index < names.length; index++)
        ScreenerPreset(
          key: 'visual-$index',
          name: names[index].$2,
          description: names[index].$3,
          category: names[index].$1,
          isCore: true,
          supported: true,
          conditionLines: const ['검증 조건'],
          conditions: const [
            ScreenerCondition(
              type: ConditionType.price,
              params: {'operator': '>', 'value': 0},
            ),
          ],
        ),
    ];
  }

  @override
  Future<ScreenerResult> run(
    ScreenerRequest request, {
    CancelToken? cancelToken,
  }) =>
      throw UnimplementedError();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Future<void> setMobileViewport(WidgetTester tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
  }

  Widget home(Brightness brightness) => ProviderScope(
        overrides: [
          screenerRepositoryProvider
              .overrideWithValue(const _VisualRepository()),
          healthProvider.overrideWith(
            (ref) async => {
              'provider': 'mock',
              'instruments': {'KR': 20, 'US': 20},
              'ma_cross_count': 8,
            },
          ),
          marketDiscoveryProvider.overrideWith((ref) async => _visualDiscovery),
        ],
        child: MaterialApp(
          theme: buildTheme(brightness),
          home: const HomeScreen(),
        ),
      );

  testWidgets('mobile home light visual', (tester) async {
    await setMobileViewport(tester);
    await tester.pumpWidget(home(Brightness.light));
    await tester.pumpAndSettle();
    await expectLater(
      find.byType(MaterialApp),
      matchesGoldenFile('goldens/mobile_home_light.png'),
    );
  });

  testWidgets('mobile home dark visual', (tester) async {
    await setMobileViewport(tester);
    await tester.pumpWidget(home(Brightness.dark));
    await tester.pumpAndSettle();
    await expectLater(
      find.byType(MaterialApp),
      matchesGoldenFile('goldens/mobile_home_dark.png'),
    );
  });

  testWidgets('320px small screen has no overflow', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(320, 568);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    await tester.pumpWidget(home(Brightness.light));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });

  testWidgets('home meets tap target and label accessibility guidelines',
      (tester) async {
    await setMobileViewport(tester);
    await tester.pumpWidget(home(Brightness.light));
    await tester.pumpAndSettle();
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
  });

  testWidgets('interactive chart visual', (tester) async {
    await setMobileViewport(tester);
    final candles = List.generate(80, (index) {
      final close = 70000 + index * 120.0 + (index.isEven ? 240 : -180);
      return StockCandle(
        date: DateTime(2026, 3, 1).add(Duration(days: index)),
        open: close - (index.isEven ? 180 : -160),
        high: close + 420,
        low: close - 380,
        close: close,
        volume: 1000000 + index * 12000,
        ma5: close - 100,
        ma20: close - 400,
        ma60: close - 900,
        ma120: close - 1500,
      );
    });
    await tester.pumpWidget(
      MaterialApp(
        theme: buildTheme(Brightness.light),
        home: Scaffold(
          appBar: AppBar(title: const Text('삼성전자 · 일봉')),
          body: SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: InteractiveCandlestickChart(
              candles: candles,
              signals: [
                ChartSignal(
                  date: candles[candles.length - 8].date,
                  type: 'ma_cross',
                  label: '5→20 상향 돌파',
                  direction: 'up',
                  isConfirmed: true,
                ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await expectLater(
      find.byType(MaterialApp),
      matchesGoldenFile('goldens/interactive_chart.png'),
    );
  });
}
