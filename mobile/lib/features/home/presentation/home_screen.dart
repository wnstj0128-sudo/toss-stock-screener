import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:toss_stock_screener/core/formatters/market_formatters.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/core/widgets/async_views.dart';
import 'package:toss_stock_screener/features/screener/data/screener_repository.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_controller.dart';
import 'package:toss_stock_screener/features/watchlist/data/market_discovery_repository.dart';

final healthProvider =
    FutureProvider.autoDispose<Map<String, dynamic>>((ref) async {
  final response =
      await ref.watch(dioProvider).get<Map<String, dynamic>>('/health');
  return response.data!;
});

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  void _quickSearch(
      WidgetRef ref, BuildContext context, ScreenerPreset preset) {
    if (!preset.supported) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
            content: Text(preset.unavailableReason ?? '현재 사용할 수 없는 조건입니다.')),
      );
      return;
    }
    final controller = ref.read(screenerControllerProvider.notifier);
    controller.applyPreset(preset);
    unawaited(controller.run());
    context.go('/screener/results');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final discovery = ref.watch(marketDiscoveryProvider);
    final presets = ref.watch(screenerPresetsProvider);
    final screener = ref.watch(screenerControllerProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('주식 조건검색')),
      body: RefreshIndicator(
        onRefresh: () async {
          ref.invalidate(marketDiscoveryProvider);
          ref.invalidate(screenerPresetsProvider);
          await Future.wait([
            ref.read(marketDiscoveryProvider.future),
            ref.read(screenerPresetsProvider.future),
          ]);
        },
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
          children: [
            Row(
              children: [
                Expanded(
                  child: Text('관심종목',
                      style: Theme.of(context).textTheme.titleLarge),
                ),
                TextButton(
                  onPressed: () => context.go('/watchlist'),
                  child: const Text('종목 검색'),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              '지금 시장의 테마와 거래가 집중된 종목을 확인하세요.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 12),
            discovery.when(
              loading: () => const SizedBox(height: 290, child: SkeletonList()),
              error: (error, stack) => FriendlyErrorView(
                message: userMessageFor(error),
                onRetry: () => ref.invalidate(marketDiscoveryProvider),
              ),
              data: (data) => _MarketInterest(data: data),
            ),
            const SizedBox(height: 28),
            Text('빠른 조건검색', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 12),
            presets.when(
              loading: () => const SizedBox(height: 240, child: SkeletonList()),
              error: (error, stack) => FriendlyErrorView(
                message: userMessageFor(error),
                onRetry: () => ref.invalidate(screenerPresetsProvider),
              ),
              data: (items) {
                final core = items
                    .where((item) => item.isCore && item.supported)
                    .toList();
                final more = items
                    .where((item) => !item.isCore && item.supported)
                    .toList();
                return Column(
                  children: [
                    GridView.builder(
                      physics: const NeverScrollableScrollPhysics(),
                      shrinkWrap: true,
                      gridDelegate:
                          const SliverGridDelegateWithFixedCrossAxisCount(
                        crossAxisCount: 2,
                        mainAxisSpacing: 12,
                        crossAxisSpacing: 12,
                        mainAxisExtent: 132,
                      ),
                      itemCount: core.length,
                      itemBuilder: (context, index) => _PresetCard(
                        preset: core[index],
                        resultCount:
                            screener.selectedPreset?.key == core[index].key &&
                                    screener.result != null
                                ? screener.result!.totalUniqueInstruments
                                : null,
                        onTap: () => _quickSearch(ref, context, core[index]),
                      ),
                    ),
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton.icon(
                        onPressed: () => _showMore(context, ref, more),
                        icon: const Icon(Icons.grid_view_outlined),
                        label: const Text('더 많은 조건 보기'),
                      ),
                    ),
                  ],
                );
              },
            ),
            const SizedBox(height: 28),
            Text('최근 실행', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 12),
            const Card(
              child: ListTile(
                leading: Icon(Icons.history),
                title: Text('저장검색을 실행하면 여기에 표시됩니다'),
                subtitle: Text('실행 이력은 로컬 SQLite에 저장됩니다.'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _showMore(
      BuildContext rootContext, WidgetRef ref, List<ScreenerPreset> presets) {
    showModalBottomSheet<void>(
      context: rootContext,
      useRootNavigator: true,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: ListView.separated(
          shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
          itemCount: presets.length,
          separatorBuilder: (_, __) => const Divider(height: 1),
          itemBuilder: (context, index) {
            final preset = presets[index];
            return ListTile(
              contentPadding: const EdgeInsets.symmetric(vertical: 6),
              leading: CircleAvatar(
                  child: Icon(_iconFor(preset.category), size: 20)),
              title: Text(preset.name),
              subtitle: Text(preset.description),
              trailing: const Icon(Icons.chevron_right),
              onTap: () {
                Navigator.pop(sheetContext);
                _quickSearch(ref, rootContext, preset);
              },
            );
          },
        ),
      ),
    );
  }
}

class _MarketInterest extends StatelessWidget {
  const _MarketInterest({required this.data});
  final MarketDiscovery data;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Card(
      color: colors.surfaceContainerLowest,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 18, 16, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: colors.tertiaryContainer,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Icon(Icons.auto_awesome_outlined, size: 20),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('지금의 시장 테마',
                          style: Theme.of(context).textTheme.titleSmall),
                      Text(
                        data.dataStatus == 'REAL_TIME'
                            ? '실시간 시장 데이터 기준'
                            : '장 마감 시장 데이터 기준',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            if (data.themes.isEmpty)
              Text(
                '테마 분류 미지원 · 실제 체결 거래대금 순위로 안내합니다.',
                style: Theme.of(context).textTheme.bodySmall,
              )
            else
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final theme in data.themes)
                    Chip(
                      avatar: Icon(
                        theme.averageChangePct >= 0
                            ? Icons.arrow_upward
                            : Icons.arrow_downward,
                        size: 15,
                      ),
                      label: Text(
                        '${theme.name} · ${theme.instrumentCount}종목',
                      ),
                    ),
                ],
              ),
            const SizedBox(height: 18),
            Row(
              children: [
                Expanded(
                  child: Text('시장 관심 종목',
                      style: Theme.of(context).textTheme.titleSmall),
                ),
                Tooltip(
                  message: data.methodology,
                  child: const Icon(Icons.info_outline, size: 18),
                ),
              ],
            ),
            const SizedBox(height: 2),
            Text(data.methodology,
                style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 8),
            for (var index = 0;
                index < data.attentionItems.take(4).length;
                index++) ...[
              _AttentionRow(item: data.attentionItems[index]),
              if (index < data.attentionItems.take(4).length - 1)
                const Divider(height: 1),
            ],
          ],
        ),
      ),
    );
  }
}

class _AttentionRow extends StatelessWidget {
  const _AttentionRow({required this.item});
  final InstrumentSummary item;

  @override
  Widget build(BuildContext context) {
    final change = item.changePct;
    final displayChange = change ?? 0;
    final isUp = displayChange > 0;
    final isDown = displayChange < 0;
    final changeColor =
        isUp ? const Color(0xFFD64545) : const Color(0xFF2563B9);
    final price = item.lastPrice == null
        ? '-'
        : formatMarketPrice(item.lastPrice!, item.currency);
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: () => context.push('/stocks/${item.market}/${item.symbol}'),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    item.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '${item.symbol} · ${item.theme ?? item.sector ?? item.exchange}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(price,
                    style: const TextStyle(
                        fontWeight: FontWeight.w600,
                        fontFeatures: [FontFeature.tabularFigures()])),
                if (change == null)
                  Text('등락률 확인 중', style: Theme.of(context).textTheme.bodySmall)
                else
                  Text(
                    '${isUp ? '▲ +' : isDown ? '▼ ' : '– '}${change.toStringAsFixed(2)}% '
                    '${isUp ? '상승' : isDown ? '하락' : '보합'}',
                    semanticsLabel:
                        '${isUp ? '상승' : isDown ? '하락' : '보합'} ${change.abs().toStringAsFixed(2)}퍼센트',
                    style: TextStyle(
                      color: isUp || isDown
                          ? changeColor
                          : Theme.of(context).colorScheme.onSurfaceVariant,
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _PresetCard extends StatelessWidget {
  const _PresetCard(
      {required this.preset, required this.onTap, this.resultCount});
  final ScreenerPreset preset;
  final VoidCallback onTap;
  final int? resultCount;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Card(
      color: colors.surfaceContainerLow,
      child: InkWell(
        key: ValueKey('quick-preset-${preset.key}'),
        borderRadius: BorderRadius.circular(18),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              CircleAvatar(
                radius: 18,
                backgroundColor: colors.primaryContainer,
                child: Icon(_iconFor(preset.category), size: 19),
              ),
              const Spacer(),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      preset.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                  ),
                  if (resultCount != null) Text('$resultCount개'),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                preset.description,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

IconData _iconFor(String category) => switch (category) {
      'trend' => Icons.trending_up,
      'rebound' => Icons.replay,
      'breakout' => Icons.open_in_full,
      'volume' => Icons.bar_chart,
      'strength' => Icons.bolt,
      _ => Icons.tune,
    };
