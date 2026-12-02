import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:toss_stock_screener/core/formatters/market_formatters.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/core/widgets/async_views.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_controller.dart';

class ScreenerResultsScreen extends ConsumerStatefulWidget {
  const ScreenerResultsScreen({super.key});

  @override
  ConsumerState<ScreenerResultsScreen> createState() =>
      _ScreenerResultsScreenState();
}

class _ScreenerResultsScreenState extends ConsumerState<ScreenerResultsScreen> {
  String sort = '거래량 배수';

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(screenerControllerProvider);
    if (state.isLoading) {
      return const Scaffold(appBar: _ResultsAppBar(), body: SkeletonList());
    }
    if (state.error != null && state.result == null) {
      return Scaffold(
        appBar: const _ResultsAppBar(),
        body: FriendlyErrorView(
          message: userMessageFor(state.error!),
          onRetry: ref.read(screenerControllerProvider.notifier).run,
        ),
      );
    }
    final result = state.result;
    if (result == null || result.items.isEmpty) {
      return const Scaffold(appBar: _ResultsAppBar(), body: EmptyResultView());
    }
    final items = [...result.items]..sort(_comparator(sort));
    return Scaffold(
      appBar: const _ResultsAppBar(),
      body: RefreshIndicator(
        onRefresh: ref.read(screenerControllerProvider.notifier).run,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '조건에 맞는 종목 ${result.totalUniqueInstruments}개',
                            key: const Key('unique-instrument-count'),
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                          if (result.totalSignals !=
                              result.totalUniqueInstruments)
                            Text(
                              '총 ${result.totalSignals}개 신호 · 현재 ${result.items.length}개 표시',
                              key: const Key('signal-count'),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          if (result.coverageStatus == 'building')
                            Text(
                              '전체 ${result.universeCount}종목 중 ${result.scannedCount}종목 분석 완료 '
                              '(${result.coveragePercent.toStringAsFixed(2)}%)',
                              key: const Key('coverage-status'),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                        ],
                      ),
                    ),
                    DropdownButton<String>(
                      value: sort,
                      underline: const SizedBox.shrink(),
                      items: const ['거래량 배수', '등락률', '시가총액', '이격도', '종목명']
                          .map(
                            (value) => DropdownMenuItem(
                              value: value,
                              child: Text(value),
                            ),
                          )
                          .toList(),
                      onChanged: (value) => setState(() => sort = value!),
                    ),
                  ],
                ),
              ),
            ),
            if (state.selectedPreset != null)
              SliverToBoxAdapter(
                child: _AppliedConditions(preset: state.selectedPreset!),
              ),
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 100),
              sliver: SliverList.builder(
                itemCount: items.length + (result.hasNext ? 1 : 0),
                itemBuilder: (context, index) {
                  if (index == items.length) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      child: Center(
                        child: state.isLoadingMore
                            ? const CircularProgressIndicator()
                            : OutlinedButton(
                                key: const Key('load-more'),
                                onPressed: ref
                                    .read(screenerControllerProvider.notifier)
                                    .loadNextPage,
                                child: const Text('다음 종목 불러오기'),
                              ),
                      ),
                    );
                  }
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: ResultCard(
                      item: items[index],
                      onTap: () => context.push(
                        '/stocks/${items[index].market}/${items[index].symbol}',
                        extra: items[index].signals,
                      ),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }

  Comparator<ScreenerResultItem> _comparator(String field) => (left, right) {
        switch (field) {
          case '등락률':
            return (right.changePct ?? double.negativeInfinity)
                .compareTo(left.changePct ?? double.negativeInfinity);
          case '시가총액':
            return (right.marketCap ?? 0).compareTo(left.marketCap ?? 0);
          case '이격도':
            final rightDistance = right.signals.isEmpty
                ? 0.0
                : right.signals.first.distancePct ?? 0;
            final leftDistance = left.signals.isEmpty
                ? 0.0
                : left.signals.first.distancePct ?? 0;
            return rightDistance.compareTo(leftDistance);
          case '종목명':
            return left.name.compareTo(right.name);
          default:
            return (right.volumeRatio20 ?? 0)
                .compareTo(left.volumeRatio20 ?? 0);
        }
      };
}

class _AppliedConditions extends StatelessWidget {
  const _AppliedConditions({required this.preset});
  final ScreenerPreset preset;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.fromLTRB(20, 0, 20, 14),
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Theme.of(context).colorScheme.surfaceContainerLow,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(preset.name, style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 8),
            for (final line in preset.conditionLines)
              Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Text('• $line'),
              ),
          ],
        ),
      );
}

class _ResultsAppBar extends StatelessWidget implements PreferredSizeWidget {
  const _ResultsAppBar();

  @override
  Widget build(BuildContext context) => AppBar(title: const Text('검색 결과'));

  @override
  Size get preferredSize => const Size.fromHeight(kToolbarHeight);
}

class ResultCard extends StatelessWidget {
  const ResultCard({required this.item, this.onTap, super.key});
  final ScreenerResultItem item;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final signal = item.signals.isEmpty ? null : item.signals.first;
    final hasChange = item.changePct != null;
    final isUp = (item.changePct ?? 0) > 0;
    final isDown = (item.changePct ?? 0) < 0;
    final price = formatMarketPrice(item.currentPrice, item.currency);
    final changeColor =
        isUp ? const Color(0xFFD64545) : const Color(0xFF2563B9);
    return Card(
      key: const Key('result-card'),
      color: Theme.of(context).colorScheme.surfaceContainerLow,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(20),
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          item.name,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        Text(
                          '${item.symbol} · ${item.market} ${item.exchange}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  SizedBox(
                    width: 88,
                    height: 42,
                    child: _Sparkline(points: item.sparkline),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              Row(
                children: [
                  Text(price, style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(width: 10),
                  if (!hasChange)
                    Text('등락률 확인 중',
                        style: Theme.of(context).textTheme.bodySmall)
                  else ...[
                    Icon(
                      isUp
                          ? Icons.arrow_upward
                          : isDown
                              ? Icons.arrow_downward
                              : Icons.remove,
                      size: 16,
                      color: isUp || isDown
                          ? changeColor
                          : Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                    Text(
                      '${isUp ? '+' : ''}${item.changePct!.toStringAsFixed(2)}% '
                      '${isUp ? '상승' : isDown ? '하락' : '보합'}',
                      style: TextStyle(
                        color: isUp || isDown
                            ? changeColor
                            : Theme.of(context).colorScheme.onSurfaceVariant,
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                  ],
                ],
              ),
              if (signal != null) ...[
                const SizedBox(height: 14),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    if (item.sector?.isNotEmpty == true)
                      Chip(
                        visualDensity: VisualDensity.compact,
                        label: Text(item.sector!),
                      ),
                    for (final value in item.signals)
                      Chip(
                        visualDensity: VisualDensity.compact,
                        label: Text(value.displayLabel),
                      ),
                  ],
                ),
                if (signal.currentShortValue != null &&
                    signal.currentLongValue != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    'MA${signal.shortWindow} ${signal.currentShortValue!.toStringAsFixed(2)}  ·  '
                    'MA${signal.longWindow} ${signal.currentLongValue!.toStringAsFixed(2)}',
                  ),
                ],
                if (item.volumeRatio20 != null)
                  Text(
                    '거래량 20일 평균 대비 ${item.volumeRatio20!.toStringAsFixed(2)}배',
                  ),
                const SizedBox(height: 5),
                Row(
                  children: [
                    Icon(
                      signal.isConfirmed
                          ? Icons.verified_outlined
                          : Icons.schedule,
                      size: 16,
                    ),
                    const SizedBox(width: 5),
                    Text(
                      '${signal.isConfirmed || item.isFinal ? '장 마감 확정' : '장중 예상 신호'}'
                      '${item.dataDate == null ? '' : ' · ${_formatDate(item.dataDate!)}'}',
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

String _formatDate(DateTime value) =>
    '${value.year}.${value.month.toString().padLeft(2, '0')}.${value.day.toString().padLeft(2, '0')}';

class _Sparkline extends StatelessWidget {
  const _Sparkline({required this.points});
  final List<SparkPoint> points;

  @override
  Widget build(BuildContext context) {
    if (points.length < 2) return const SizedBox.shrink();
    return LineChart(
      LineChartData(
        titlesData: const FlTitlesData(show: false),
        borderData: FlBorderData(show: false),
        gridData: const FlGridData(show: false),
        lineTouchData: const LineTouchData(enabled: false),
        lineBarsData: [
          LineChartBarData(
            spots: [
              for (var index = 0; index < points.length; index++)
                FlSpot(index.toDouble(), points[index].close),
            ],
            isCurved: true,
            dotData: const FlDotData(show: false),
            barWidth: 2,
            color: Theme.of(context).colorScheme.primary,
          ),
        ],
      ),
    );
  }
}
