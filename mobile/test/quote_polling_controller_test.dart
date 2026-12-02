import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/features/stock_detail/data/stock_detail_repository.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';
import 'package:toss_stock_screener/features/stock_detail/presentation/quote_polling_controller.dart';

class FakeStockRepository implements StockDetailRepositoryBase {
  int quoteCalls = 0;

  @override
  Future<CandleSeries> getCandles(StockRangeKey key) =>
      throw UnimplementedError();

  @override
  Future<Map<String, dynamic>> getDetail(StockKey key) =>
      throw UnimplementedError();

  @override
  Future<StockQuote> getQuote(StockKey key) async {
    quoteCalls += 1;
    return StockQuote(
      lastPrice: 100,
      previousClose: 99,
      change: 1,
      changePct: 1.01,
      timestamp: DateTime(2026, 7, 29, 14),
      marketStatus: 'OPEN',
      dataStatus: 'DELAYED',
      currentCandle: StockCandle(
        date: DateTime(2026, 7, 29),
        open: 99,
        high: 101,
        low: 98,
        close: 100,
        volume: 1000,
        isFinal: false,
      ),
    );
  }
}

void main() {
  test('polling을 시작하고 pause·dispose 시 Timer를 정리한다', () async {
    final repository = FakeStockRepository();
    final controller = QuotePollingController(
      repository,
      (market: 'KR', symbol: '005930'),
      interval: const Duration(seconds: 1),
    );
    await controller.start();
    expect(repository.quoteCalls, 1);
    expect(controller.hasActiveTimer, isTrue);

    controller.pause();
    expect(controller.hasActiveTimer, isFalse);
    controller.resume();
    await Future<void>.delayed(Duration.zero);
    expect(repository.quoteCalls, 2);
    expect(controller.hasActiveTimer, isTrue);

    controller.dispose();
    expect(controller.hasActiveTimer, isFalse);
  });
}
