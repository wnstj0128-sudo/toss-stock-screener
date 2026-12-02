import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/core/formatters/market_formatters.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/core/widgets/async_views.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/stock_detail/data/stock_detail_repository.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';
import 'package:toss_stock_screener/features/stock_detail/presentation/interactive_candlestick_chart.dart';
import 'package:toss_stock_screener/features/stock_detail/presentation/quote_polling_controller.dart';

class StockDetailScreen extends ConsumerStatefulWidget {
  const StockDetailScreen({
    required this.market,
    required this.symbol,
    this.searchSignals = const [],
    super.key,
  });
  final String market;
  final String symbol;
  final List<CrossSignal> searchSignals;

  @override
  ConsumerState<StockDetailScreen> createState() => _StockDetailScreenState();
}

class _StockDetailScreenState extends ConsumerState<StockDetailScreen>
    with WidgetsBindingObserver {
  String range = '6m';

  StockKey get key => (market: widget.market, symbol: widget.symbol);
  StockRangeKey get rangeKey =>
      (market: widget.market, symbol: widget.symbol, range: range);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ref.read(stockQuoteProvider(key).notifier).start();
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final controller = ref.read(stockQuoteProvider(key).notifier);
    if (state == AppLifecycleState.resumed) {
      controller.resume();
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.inactive ||
        state == AppLifecycleState.detached) {
      controller.pause();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    ref.read(stockQuoteProvider(key).notifier).pause();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final detail = ref.watch(stockDetailProvider(key));
    final candles = ref.watch(stockCandlesProvider(rangeKey));
    final quote = ref.watch(stockQuoteProvider(key));
    return Scaffold(
      appBar: AppBar(title: Text(widget.symbol)),
      body: detail.when(
        loading: () => const SkeletonList(),
        error: (error, stack) => FriendlyErrorView(
          message: userMessageFor(error),
          onRetry: () => ref.invalidate(stockDetailProvider(key)),
        ),
        data: (data) => _StockTabs(
          detail: data,
          candles: candles,
          quote: quote,
          searchSignals: widget.searchSignals,
          range: range,
          onRangeChanged: (value) => setState(() => range = value),
          onRetryCandles: () => ref.invalidate(stockCandlesProvider(rangeKey)),
        ),
      ),
    );
  }
}

class _StockTabs extends StatelessWidget {
  const _StockTabs({
    required this.detail,
    required this.candles,
    required this.quote,
    required this.searchSignals,
    required this.range,
    required this.onRangeChanged,
    required this.onRetryCandles,
  });

  final Map<String, dynamic> detail;
  final AsyncValue<CandleSeries> candles;
  final AsyncValue<StockQuote> quote;
  final List<CrossSignal> searchSignals;
  final String range;
  final ValueChanged<String> onRangeChanged;
  final VoidCallback onRetryCandles;

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 5,
      child: Column(
        children: [
          _QuoteHeader(detail: detail, quote: quote),
          const TabBar(
            isScrollable: true,
            tabs: [
              Tab(text: '요약'),
              Tab(text: '차트'),
              Tab(text: '기술지표'),
              Tab(text: '재무'),
              Tab(text: '뉴스·공시'),
            ],
          ),
          Expanded(
            child: TabBarView(
              children: [
                _Summary(detail: detail, quote: quote.asData?.value),
                _ChartPanel(
                  series: candles,
                  quote: quote.asData?.value,
                  searchSignals: searchSignals,
                  range: range,
                  onRangeChanged: onRangeChanged,
                  onRetry: onRetryCandles,
                ),
                _Technical(detail: detail),
                const _ComingSoon(text: '현재 데이터 공급자에서 재무 시계열을 지원하지 않습니다.'),
                const _ComingSoon(text: '현재 데이터 공급자에서 뉴스·공시를 지원하지 않습니다.'),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _QuoteHeader extends StatelessWidget {
  const _QuoteHeader({required this.detail, required this.quote});
  final Map<String, dynamic> detail;
  final AsyncValue<StockQuote> quote;

  @override
  Widget build(BuildContext context) {
    final instrument = Map<String, dynamic>.from(detail['instrument'] as Map);
    final value = quote.asData?.value;
    final isUp = (value?.change ?? 0) > 0;
    final isDown = (value?.change ?? 0) < 0;
    final changeColor =
        isUp ? const Color(0xFFD64545) : const Color(0xFF2563B9);
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${instrument['name']}',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                Text('${instrument['symbol']} · ${instrument['exchange']}'),
                const SizedBox(height: 8),
                if (value == null)
                  quote.hasError
                      ? Text(
                          '시세 갱신 실패',
                          style: TextStyle(
                            color: Theme.of(context).colorScheme.error,
                          ),
                        )
                      : const SizedBox(
                          width: 120,
                          child: LinearProgressIndicator(),
                        )
                else
                  Text(
                    _formatPrice(value.lastPrice, '${instrument['currency']}'),
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
              ],
            ),
          ),
          if (value != null)
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                if (value.changePct == null)
                  Text(
                    '등락률 확인 중',
                    style: Theme.of(context).textTheme.bodySmall,
                  )
                else
                  Text(
                    '${isUp ? '▲ +' : isDown ? '▼ ' : '– '}${value.changePct!.toStringAsFixed(2)}% '
                    '${isUp ? '상승' : isDown ? '하락' : '보합'}',
                    style: TextStyle(
                      color: isUp || isDown
                          ? changeColor
                          : Theme.of(context).colorScheme.onSurfaceVariant,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                const SizedBox(height: 6),
                _DataStatus(quote: value),
              ],
            ),
        ],
      ),
    );
  }
}

class _DataStatus extends StatelessWidget {
  const _DataStatus({required this.quote});
  final StockQuote quote;

  @override
  Widget build(BuildContext context) {
    final label = switch (quote.dataStatus) {
      'REAL_TIME' => quote.isMarketOpen ? '실시간 · 5초 간격 갱신' : '실시간',
      'MARKET_CLOSED' => '장 마감',
      'DELAYED' => '지연 데이터',
      'DISCONNECTED' => '데이터 연결 끊김',
      _ => quote.isMarketOpen ? '갱신 중' : '장 상태 확인 중',
    };
    return Semantics(
      label: '시세 상태 $label',
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            quote.isMarketOpen ? Icons.circle : Icons.check_circle_outline,
            size: 10,
            color: quote.isMarketOpen
                ? Colors.teal
                : Theme.of(context).colorScheme.outline,
          ),
          const SizedBox(width: 5),
          Text(
            '$label · ${_formatTime(quote.timestamp)}',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary({required this.detail, required this.quote});
  final Map<String, dynamic> detail;
  final StockQuote? quote;

  @override
  Widget build(BuildContext context) {
    final instrument = Map<String, dynamic>.from(detail['instrument'] as Map);
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('시세 요약', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 14),
                _SummaryRow(
                  label: '전일 종가',
                  value: quote?.previousClose == null
                      ? quote == null
                          ? '-'
                          : '기준가 확인 중'
                      : _formatPrice(
                          quote!.previousClose!,
                          '${instrument['currency']}',
                        ),
                ),
                _SummaryRow(
                  label: '전일 대비',
                  value: quote?.change == null
                      ? '-'
                      : '${quote!.change! >= 0 ? '+' : ''}${quote!.change!.toStringAsFixed(2)}',
                ),
                _SummaryRow(
                  label: '상태',
                  value: quote?.marketStatus == 'OPEN' ? '장 운영 중' : '장 마감',
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('종목 정보', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 14),
                _SummaryRow(
                  label: '섹터',
                  value: '${instrument['sector'] ?? '-'}',
                ),
                _SummaryRow(
                  label: '업종',
                  value: '${instrument['industry'] ?? '-'}',
                ),
                _SummaryRow(
                  label: '테마',
                  value: '${instrument['theme'] ?? '-'}',
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _SummaryRow extends StatelessWidget {
  const _SummaryRow({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          children: [
            Expanded(
              child: Text(label, style: Theme.of(context).textTheme.bodySmall),
            ),
            Text(value),
          ],
        ),
      );
}

class _ChartPanel extends StatelessWidget {
  const _ChartPanel({
    required this.series,
    required this.quote,
    required this.searchSignals,
    required this.range,
    required this.onRangeChanged,
    required this.onRetry,
  });
  final AsyncValue<CandleSeries> series;
  final StockQuote? quote;
  final List<CrossSignal> searchSignals;
  final String range;
  final ValueChanged<String> onRangeChanged;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
        children: [
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: SegmentedButton<String>(
              key: const Key('chart-range-selector'),
              segments: const [
                ButtonSegment(value: '1d', label: Text('1일')),
                ButtonSegment(value: '5d', label: Text('5일')),
                ButtonSegment(value: '1m', label: Text('1개월')),
                ButtonSegment(value: '3m', label: Text('3개월')),
                ButtonSegment(value: '6m', label: Text('6개월')),
                ButtonSegment(value: '1y', label: Text('1년')),
              ],
              selected: {range},
              onSelectionChanged: (value) => onRangeChanged(value.first),
            ),
          ),
          const SizedBox(height: 12),
          series.when(
            loading: () => const SizedBox(height: 430, child: SkeletonList()),
            error: (error, stack) => SizedBox(
              height: 430,
              child: FriendlyErrorView(
                message: userMessageFor(error),
                onRetry: onRetry,
              ),
            ),
            data: (value) {
              final combinedSignals = <String, ChartSignal>{
                for (final signal in value.signals)
                  '${signal.date.toIso8601String()}|${signal.type}|${signal.label}':
                      signal,
                for (final signal in searchSignals)
                  if (signal.signalDate != null)
                    '${signal.signalDate!.toIso8601String()}|${signal.type}|${signal.displayLabel}':
                        ChartSignal(
                      date: signal.signalDate!,
                      type: signal.type,
                      label: signal.displayLabel,
                      direction: signal.direction,
                      distancePct: signal.distancePct,
                      volumeRatio: signal.volumeRatio20,
                      isConfirmed: signal.isConfirmed,
                    ),
              };
              return InteractiveCandlestickChart(
                key: ValueKey('candle-chart-$range'),
                candles: value.candles,
                signals: combinedSignals.values.toList(),
                quote: quote,
              );
            },
          ),
          const SizedBox(height: 8),
          Text(
            '일봉 데이터 · 좌우 드래그 / 핀치 확대 / 길게 눌러 OHLC 확인 / 더블탭 초기화',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      );
}

class _Technical extends StatelessWidget {
  const _Technical({required this.detail});
  final Map<String, dynamic> detail;

  @override
  Widget build(BuildContext context) {
    final indicators = detail['indicators'] as Map<String, dynamic>? ?? {};
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        for (final key in [
          'ma5',
          'ma20',
          'ma60',
          'ma120',
          'rsi14',
          'macd',
          'macd_signal',
        ])
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Card(
              child: ListTile(
                title: Text(key.toUpperCase()),
                trailing: Text('${indicators[key] ?? '-'}'),
              ),
            ),
          ),
      ],
    );
  }
}

class _ComingSoon extends StatelessWidget {
  const _ComingSoon({required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Text(text, textAlign: TextAlign.center),
        ),
      );
}

String _formatPrice(double price, String currency) =>
    formatMarketPrice(price, currency);

String _formatTime(DateTime value) =>
    '${value.year}.${value.month.toString().padLeft(2, '0')}.${value.day.toString().padLeft(2, '0')} '
    '${value.hour.toString().padLeft(2, '0')}:${value.minute.toString().padLeft(2, '0')}';
