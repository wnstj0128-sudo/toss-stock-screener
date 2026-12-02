import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';
import 'package:toss_stock_screener/features/stock_detail/presentation/interactive_candlestick_chart.dart';

List<StockCandle> candles(int count) => List.generate(count, (index) {
      final close = 100 + index.toDouble();
      return StockCandle(
        date: DateTime(2026, 1, 1).add(Duration(days: index)),
        open: close - 1,
        high: close + 2,
        low: close - 2,
        close: close,
        volume: 1000 + index * 20,
        ma5: close - 1,
        ma20: close - 2,
        ma60: close - 3,
        ma120: close - 4,
      );
    });

void main() {
  test('같은 timestamp 캔들은 교체하고 새 timestamp는 추가한다', () {
    final source = candles(2);
    final replaced = mergeCurrentCandle(
      source,
      StockCandle(
        date: source.last.date,
        open: 150,
        high: 160,
        low: 145,
        close: 158,
        volume: 5000,
        isFinal: false,
      ),
    );
    expect(replaced, hasLength(2));
    expect(replaced.last.close, 158);
    expect(replaced.last.ma20, source.last.ma20);

    final appended = mergeCurrentCandle(
      replaced,
      StockCandle(
        date: source.last.date.add(const Duration(days: 1)),
        open: 158,
        high: 162,
        low: 157,
        close: 161,
        volume: 2000,
        isFinal: false,
      ),
    );
    expect(appended, hasLength(3));
  });

  testWidgets('Crosshair 선택 시 OHLC Tooltip을 표시한다', (tester) async {
    final values = candles(80);
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: InteractiveCandlestickChart(candles: values, signals: const []),
        ),
      ),
    );
    final chart = find.byKey(const Key('interactive-candle-gesture'));
    await tester.longPressAt(tester.getCenter(chart));
    await tester.pump();
    expect(find.byKey(const Key('ohlc-tooltip')), findsOneWidget);
    expect(find.textContaining('시 '), findsOneWidget);
  });

  testWidgets('가격 갱신 후에도 확대 viewport를 유지한다', (tester) async {
    final values = candles(80);
    Widget app(StockQuote? quote) => MaterialApp(
          home: Scaffold(
            body: InteractiveCandlestickChart(
              candles: values,
              signals: const [],
              quote: quote,
            ),
          ),
        );
    await tester.pumpWidget(app(null));
    final chart = find.byKey(const Key('interactive-candle-gesture'));
    final center = tester.getCenter(chart);
    final first = await tester.startGesture(center - const Offset(30, 0));
    final second = await tester.startGesture(center + const Offset(30, 0));
    await first.moveTo(center - const Offset(90, 0));
    await second.moveTo(center + const Offset(90, 0));
    await tester.pump();
    await first.up();
    await second.up();
    await tester.pump(const Duration(milliseconds: 100));
    final viewportBefore = tester
        .widgetList<SizedBox>(find.byType(SizedBox))
        .map((value) => value.key)
        .whereType<ValueKey<String>>()
        .firstWhere((key) => key.value.startsWith('chart-viewport-'));

    final last = values.last;
    await tester.pumpWidget(
      app(
        StockQuote(
          lastPrice: last.close + 1,
          previousClose: last.close - 1,
          change: 2,
          changePct: 1,
          timestamp: DateTime(2026, 7, 29, 15, 30),
          marketStatus: 'OPEN',
          dataStatus: 'DELAYED',
          currentCandle: StockCandle(
            date: last.date,
            open: last.open,
            high: last.high + 1,
            low: last.low,
            close: last.close + 1,
            volume: last.volume + 100,
            isFinal: false,
          ),
        ),
      ),
    );
    final viewportAfter = tester
        .widgetList<SizedBox>(find.byType(SizedBox))
        .map((value) => value.key)
        .whereType<ValueKey<String>>()
        .firstWhere((key) => key.value.startsWith('chart-viewport-'));
    expect(viewportAfter, viewportBefore);
    await tester.pump(const Duration(milliseconds: 100));
  });
}
