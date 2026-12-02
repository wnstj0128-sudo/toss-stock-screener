import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/features/screener/data/screener_repository.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_controller.dart';

const condition = ScreenerCondition(
  type: ConditionType.price,
  params: {'operator': '>', 'value': 0},
);

const item = ScreenerResultItem(
  market: 'KR',
  exchange: 'KOSPI',
  symbol: '005930',
  name: '삼성전자',
  currency: 'KRW',
  currentPrice: 84200,
  changePct: 1.2,
  marketCap: null,
  volumeRatio20: 1.5,
  signals: [],
  sparkline: [],
);

ScreenerResult result({int page = 1, bool hasNext = false}) => ScreenerResult(
      items: const [item],
      totalUniqueInstruments: 1,
      totalSignals: 1,
      page: page,
      pageSize: 30,
      hasNext: hasNext,
    );

class QueueRepository implements ScreenerRepositoryBase {
  final List<Future<ScreenerResult>> responses = [];

  @override
  Future<List<ScreenerPreset>> fetchPresets() async => [];

  @override
  Future<List<ConditionCatalogItem>> fetchConditionCatalog() async => [];

  @override
  Future<ScreenerResult> run(
    ScreenerRequest request, {
    CancelToken? cancelToken,
  }) =>
      responses.removeAt(0);
}

void main() {
  test('시장과 조건 변경 시 이전 결과와 count를 초기화한다', () async {
    final repository = QueueRepository()..responses.add(Future.value(result()));
    final controller = ScreenerController(repository)
      ..applyTemplate(const [condition]);
    await controller.run();
    expect(controller.state.result?.totalUniqueInstruments, 1);

    controller.setMarkets(const ['US']);
    expect(controller.state.result, isNull);

    repository.responses.add(Future.value(result()));
    await controller.run();
    controller.addCondition(condition);
    expect(controller.state.result, isNull);
  });

  test('새 검색을 시작하는 즉시 이전 count를 숨긴다', () async {
    final completer = Completer<ScreenerResult>();
    final repository = QueueRepository()
      ..responses.add(Future.value(result()))
      ..responses.add(completer.future);
    final controller = ScreenerController(repository)
      ..applyTemplate(const [condition]);
    await controller.run();
    expect(controller.state.result, isNotNull);

    final pending = controller.run();
    expect(controller.state.isLoading, isTrue);
    expect(controller.state.result, isNull);
    completer.complete(result());
    await pending;
    expect(controller.state.result?.totalUniqueInstruments, 1);
  });

  test('추가 페이지의 같은 복합키 종목은 중복 카드로 병합하지 않는다', () async {
    final repository = QueueRepository()
      ..responses.add(Future.value(result(hasNext: true)))
      ..responses.add(Future.value(result(page: 2)));
    final controller = ScreenerController(repository)
      ..applyTemplate(const [condition]);
    await controller.run();
    await controller.loadNextPage();
    expect(controller.state.result?.items, hasLength(1));
    expect(controller.state.result?.page, 2);
  });
}
