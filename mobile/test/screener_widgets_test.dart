import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/core/widgets/async_views.dart';
import 'package:toss_stock_screener/features/home/presentation/home_screen.dart';
import 'package:toss_stock_screener/features/screener/data/screener_repository.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_results_screen.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_screen.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_controller.dart';
import 'package:toss_stock_screener/features/settings/presentation/settings_screen.dart';
import 'package:toss_stock_screener/features/watchlist/data/market_discovery_repository.dart';
import 'package:toss_stock_screener/features/watchlist/presentation/watchlist_screen.dart';

const testDiscovery = MarketDiscovery(
  market: 'KR',
  themes: [
    MarketThemeSummary(
      name: 'AI',
      instrumentCount: 4,
      totalTradingValue: 1000000000,
      averageChangePct: 1.2,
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
      changePct: 2.1,
    ),
  ],
  methodology: '최근 거래일 거래대금 기준 · 사용자 조회 수 아님',
  dataStatus: 'DEVELOPMENT',
);

const testQuickPreset = ScreenerPreset(
  key: 'trend_breakout',
  name: '추세 돌파',
  description: '주요 이동평균선을 상향 돌파한 종목',
  category: 'trend',
  isCore: true,
  supported: true,
  conditionLines: ['MA5가 MA20·60·120 중 하나를 돌파'],
  conditions: [
    ScreenerCondition(
      type: ConditionType.maCross,
      params: {
        'short_window': 5,
        'long_windows': [20, 60, 120],
        'direction': 'up',
      },
    ),
  ],
);

const testCatalog = [
  ConditionCatalogItem(
    id: 'ma_compare',
    category: '이동평균',
    label: '이동평균선 비교·교차',
    description: '두 이동평균선을 비교합니다.',
    type: ConditionType.maCompare,
    supported: true,
    defaultParams: {
      'left_period': 5,
      'operator': 'cross_above',
      'right_period': 20,
      'confirmed_only': true,
    },
    fields: [
      ConditionParameterField(
        key: 'left_period',
        label: '기준 이동평균선',
        type: 'select',
        required: true,
        options: [
          ConditionParameterOption(value: 5, label: 'MA5'),
          ConditionParameterOption(value: 20, label: 'MA20'),
          ConditionParameterOption(value: 60, label: 'MA60'),
          ConditionParameterOption(value: 200, label: 'MA200'),
        ],
      ),
      ConditionParameterField(
        key: 'operator',
        label: '비교 방식',
        type: 'select',
        required: true,
        options: [
          ConditionParameterOption(value: '>', label: '위에 있음 (>)'),
          ConditionParameterOption(
            value: 'cross_above',
            label: '상향 돌파',
          ),
          ConditionParameterOption(
            value: 'cross_below',
            label: '하향 돌파',
          ),
        ],
      ),
      ConditionParameterField(
        key: 'right_period',
        label: '비교 이동평균선',
        type: 'select',
        required: true,
        options: [
          ConditionParameterOption(value: 5, label: 'MA5'),
          ConditionParameterOption(value: 20, label: 'MA20'),
          ConditionParameterOption(value: 60, label: 'MA60'),
          ConditionParameterOption(value: 200, label: 'MA200'),
        ],
      ),
      ConditionParameterField(
        key: 'confirmed_only',
        label: '완성된 일봉만 사용',
        type: 'boolean',
        options: [],
      ),
    ],
    editorType: 'ma_comparison',
    backtestSupported: true,
  ),
  ConditionCatalogItem(
    id: 'macd',
    category: '기술적 지표',
    label: 'MACD',
    description: '현재 데이터 공급자에서 지원하지 않습니다.',
    type: null,
    supported: false,
    defaultParams: {},
    fields: [],
    editorType: 'unavailable',
    backtestSupported: false,
    reason: '평가기 미지원',
  ),
];

class FakeRepository implements ScreenerRepositoryBase {
  FakeRepository({this.presets = const [testQuickPreset]});
  final List<ScreenerPreset> presets;

  @override
  Future<ScreenerResult> run(ScreenerRequest request, {cancelToken}) async =>
      const ScreenerResult(
        items: [],
        totalUniqueInstruments: 0,
        totalSignals: 0,
        page: 1,
        pageSize: 30,
        hasNext: false,
      );

  @override
  Future<List<ScreenerPreset>> fetchPresets() async => presets;

  @override
  Future<List<ConditionCatalogItem>> fetchConditionCatalog() async =>
      testCatalog;
}

Widget testApp(Widget child) => ProviderScope(
      overrides: [
        screenerRepositoryProvider.overrideWithValue(FakeRepository()),
        healthProvider.overrideWith((ref) async => {'status': 'ok'}),
      ],
      child: MaterialApp(home: child),
    );

void main() {
  testWidgets('조건 카드를 추가하고 삭제한다', (tester) async {
    await tester.pumpWidget(testApp(const ScreenerScreen()));
    await tester.tap(find.byKey(const Key('add-condition')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('confirm-condition')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('이 조건 추가'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('condition-card')), findsOneWidget);
    await tester.tap(find.byKey(const Key('delete-condition')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('empty-conditions')), findsOneWidget);
  });

  testWidgets('빠른 조건검색 프리셋을 선택한다', (tester) async {
    await tester.pumpWidget(testApp(const ScreenerScreen()));
    await tester.pumpAndSettle();
    await tester.tap(
      find.byKey(const ValueKey('quick-filter-trend_breakout')),
    );
    await tester.pumpAndSettle();
    expect(find.text('주요 이동평균선을 상향 돌파한 종목'), findsOneWidget);
    expect(find.byKey(const Key('condition-card')), findsOneWidget);
  });

  testWidgets('임의 MA 조합과 교차 연산을 선택해 조건을 추가한다', (tester) async {
    await tester.pumpWidget(testApp(const ScreenerScreen()));
    await tester.tap(find.byKey(const Key('add-condition')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('condition-field-left_period')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('MA60').last);
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('condition-field-operator')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('하향 돌파').last);
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('condition-field-right_period')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('MA200').last);
    await tester.pumpAndSettle();
    expect(find.text('MA60가 MA200 하향 돌파'), findsOneWidget);

    await tester.ensureVisible(find.byKey(const Key('confirm-condition')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('confirm-condition')));
    await tester.pumpAndSettle();
    expect(find.text('MA60가 MA200 하향 돌파'), findsOneWidget);
  });

  testWidgets('평가기가 없는 조건은 선택 목록에 노출하지 않는다', (tester) async {
    await tester.pumpWidget(testApp(const ScreenerScreen()));
    await tester.tap(find.byKey(const Key('add-condition')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('condition-category')));
    await tester.pumpAndSettle();
    expect(find.text('기술적 지표'), findsNothing);
    await tester.tap(find.text('이동평균').last);
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('condition-type')));
    await tester.pumpAndSettle();
    expect(find.text('MACD'), findsNothing);
  });

  testWidgets('상세 조건 AND OR 조합을 변경한다', (tester) async {
    await tester.pumpWidget(testApp(const ScreenerScreen()));
    await tester.tap(find.text('하나라도 충족'));
    await tester.pumpAndSettle();
    final scope = ProviderScope.containerOf(
      tester.element(find.byType(ScreenerScreen)),
    );
    expect(scope.read(screenerControllerProvider).logic, 'OR');
  });

  testWidgets('검색 결과 카드는 종목명과 신호를 표시한다', (tester) async {
    const item = ScreenerResultItem(
      market: 'KR',
      exchange: 'KOSPI',
      symbol: '900000',
      name: '한빛전자',
      currency: 'KRW',
      currentPrice: 120,
      changePct: 2.3,
      marketCap: 100000000000,
      volumeRatio20: 1.8,
      signals: [
        CrossSignal(
          shortWindow: 5,
          longWindow: 20,
          direction: 'up',
          currentShortValue: 110,
          currentLongValue: 108,
          distancePct: 1.85,
          volumeRatio20: 1.8,
          isConfirmed: true,
          label: '5→20 상향 돌파',
        ),
      ],
      sparkline: [],
    );
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: ResultCard(item: item)),
      ),
    );
    expect(find.text('한빛전자'), findsOneWidget);
    expect(find.textContaining('장 마감 확정'), findsOneWidget);
    expect(find.text('5→20 상향 돌파'), findsOneWidget);
  });

  testWidgets('서버 연결 실패 메시지를 표시한다', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: FriendlyErrorView(message: '로컬 서버에 연결할 수 없습니다.')),
    );
    expect(find.textContaining('연결할 수 없습니다'), findsOneWidget);
  });

  testWidgets('빈 검색 결과 화면을 표시한다', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: EmptyResultView()));
    expect(find.text('조건에 맞는 종목이 없습니다'), findsOneWidget);
  });

  testWidgets('API 고유 종목 수와 복수 신호 수를 구분해 표시한다', (tester) async {
    const result = ScreenerResult(
      items: [
        ScreenerResultItem(
          market: 'KR',
          exchange: 'KOSPI',
          symbol: '005930',
          name: '삼성전자',
          currency: 'KRW',
          currentPrice: 84200,
          changePct: 2.1,
          marketCap: null,
          volumeRatio20: 1.8,
          signals: [
            CrossSignal(label: '5→20 상향 돌파'),
            CrossSignal(label: '5→60 상향 돌파', longWindow: 60),
          ],
          sparkline: [],
        ),
      ],
      totalUniqueInstruments: 1,
      totalSignals: 2,
      page: 1,
      pageSize: 30,
      hasNext: false,
    );
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          screenerControllerProvider.overrideWith((ref) {
            final controller = ScreenerController(FakeRepository());
            controller.loadResult(markets: const ['KR'], result: result);
            return controller;
          }),
        ],
        child: const MaterialApp(home: ScreenerResultsScreen()),
      ),
    );
    expect(find.text('조건에 맞는 종목 1개'), findsOneWidget);
    expect(find.textContaining('총 2개 신호'), findsOneWidget);
    expect(find.byKey(const Key('result-card')), findsOneWidget);
  });

  testWidgets('설정 화면에 서버 URL 입력창이나 내부 주소를 노출하지 않는다', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          healthProvider.overrideWith((ref) async => {'status': 'ok'}),
        ],
        child: const MaterialApp(home: SettingsScreen()),
      ),
    );
    await tester.pump();
    expect(find.byType(TextField), findsNothing);
    expect(find.textContaining('http://'), findsNothing);
    expect(find.textContaining('서버 주소'), findsNothing);
    expect(find.textContaining('데이터 서버'), findsOneWidget);
  });

  testWidgets('홈에 핵심 빠른 조건검색 6개를 표시한다', (tester) async {
    const names = ['추세 돌파', '눌림목', '박스권 돌파', '거래량 급증', '신고가 돌파', '과매도 반등'];
    final presets = <ScreenerPreset>[
      for (var index = 0; index < names.length; index++)
        ScreenerPreset(
          key: 'preset-$index',
          name: names[index],
          description: '설명',
          category: 'trend',
          isCore: true,
          supported: true,
          conditionLines: const ['조건'],
          conditions: const [
            ScreenerCondition(
              type: ConditionType.price,
              params: {'operator': '>', 'value': 0},
            ),
          ],
        ),
      const ScreenerPreset(
        key: 'unsupported-preset',
        name: '미지원 빠른 조건',
        description: '평가기 없음',
        category: 'technical',
        isCore: false,
        supported: false,
        conditionLines: [],
        conditions: [],
      ),
    ];
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          screenerRepositoryProvider
              .overrideWithValue(FakeRepository(presets: presets)),
          healthProvider.overrideWith(
            (ref) async => {
              'provider': 'mock',
              'instruments': {'KR': 20, 'US': 20},
              'ma_cross_count': 0,
            },
          ),
          marketDiscoveryProvider.overrideWith((ref) async => testDiscovery),
        ],
        child: const MaterialApp(home: HomeScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('지금의 시장 테마'), findsOneWidget);
    expect(find.text('시장 관심 종목'), findsOneWidget);
    await tester.drag(
      find.byType(ListView).first,
      const Offset(0, -700),
    );
    await tester.pumpAndSettle();
    for (final name in names) {
      expect(find.text(name), findsOneWidget);
    }
    expect(find.text('더 많은 조건 보기'), findsOneWidget);
    await tester.tap(find.text('더 많은 조건 보기'));
    await tester.pumpAndSettle();
    expect(find.text('미지원 빠른 조건'), findsNothing);
  });

  testWidgets('종목 검색은 5개만 미리 보고 한 개의 더보기 창을 연다', (tester) async {
    final instruments = [
      for (var index = 0; index < 8; index++)
        InstrumentSummary(
          market: 'KR',
          exchange: 'KOSPI',
          symbol: '00$index',
          name: '검색종목$index',
          currency: 'KRW',
          theme: '테마',
        ),
    ];
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          instrumentSearchProvider.overrideWith(
            (ref, query) async =>
                InstrumentSearchResult(items: instruments, total: 8),
          ),
        ],
        child: const MaterialApp(home: WatchlistScreen()),
      ),
    );
    await tester.enterText(
        find.byKey(const Key('instrument-search-field')), '검색');
    await tester.pump(const Duration(milliseconds: 350));
    await tester.pumpAndSettle();

    expect(find.text('검색 결과 8개'), findsOneWidget);
    expect(find.byKey(const Key('open-all-search-results')), findsOneWidget);
    expect(find.text('검색종목0'), findsOneWidget);
    expect(find.text('검색종목5'), findsNothing);

    await tester.tap(find.byKey(const Key('open-all-search-results')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('all-search-results-title')), findsOneWidget);
    expect(find.text('검색종목5'), findsOneWidget);
    expect(find.byKey(const Key('open-all-search-results')), findsOneWidget);
  });
}
