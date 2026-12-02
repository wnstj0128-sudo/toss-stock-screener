import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/core/widgets/async_views.dart';
import 'package:toss_stock_screener/features/watchlist/data/market_discovery_repository.dart';
import 'package:toss_stock_screener/features/watchlist/data/watchlist_store.dart';

class WatchlistScreen extends ConsumerStatefulWidget {
  const WatchlistScreen({super.key});

  @override
  ConsumerState<WatchlistScreen> createState() => _WatchlistScreenState();
}

class _WatchlistScreenState extends ConsumerState<WatchlistScreen> {
  final _searchController = TextEditingController();
  Timer? _debounce;
  String _query = '';

  @override
  void dispose() {
    _debounce?.cancel();
    _searchController.dispose();
    super.dispose();
  }

  void _onQueryChanged(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () {
      if (mounted) setState(() => _query = value.trim());
    });
  }

  @override
  Widget build(BuildContext context) {
    final results =
        _query.isEmpty ? null : ref.watch(instrumentSearchProvider(_query));
    final watchlist = ref.watch(watchlistProvider);
    final savedKeys =
        watchlist.valueOrNull?.map((item) => item.uniqueKey).toSet() ??
            const <String>{};
    return Scaffold(
      appBar: AppBar(title: const Text('관심종목')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
        children: [
          TextField(
            key: const Key('instrument-search-field'),
            controller: _searchController,
            onChanged: _onQueryChanged,
            textInputAction: TextInputAction.search,
            decoration: InputDecoration(
              hintText: '종목명 또는 종목코드 검색',
              prefixIcon: const Icon(Icons.search),
              suffixIcon: _query.isEmpty && _searchController.text.isEmpty
                  ? null
                  : IconButton(
                      tooltip: '검색어 지우기',
                      onPressed: () {
                        _debounce?.cancel();
                        _searchController.clear();
                        setState(() => _query = '');
                      },
                      icon: const Icon(Icons.close),
                    ),
            ),
          ),
          const SizedBox(height: 18),
          if (results == null)
            watchlist.when(
              loading: () => const SizedBox(height: 220, child: SkeletonList()),
              error: (error, stack) => FriendlyErrorView(
                message: '관심종목을 불러올 수 없습니다.',
                onRetry: () => ref.invalidate(watchlistProvider),
              ),
              data: (items) => items.isEmpty
                  ? const _WatchlistEmptyState()
                  : _SavedWatchlist(
                      items: items,
                      onToggle: _toggleWatchlist,
                    ),
            ),
          if (results != null)
            results.when(
              loading: () => const SizedBox(height: 260, child: SkeletonList()),
              error: (error, stack) => FriendlyErrorView(
                message: userMessageFor(error),
                onRetry: () => ref.invalidate(instrumentSearchProvider(_query)),
              ),
              data: (data) => _SearchPreview(
                query: _query,
                result: data,
                savedKeys: savedKeys,
                onOpen: (result) => _openAllResults(result, savedKeys),
                onToggle: _toggleWatchlist,
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _toggleWatchlist(InstrumentSummary item) async {
    await ref.read(watchlistProvider.notifier).toggle(item);
  }

  void _openAllResults(
    InstrumentSearchResult result,
    Set<String> initialSavedKeys,
  ) {
    showModalBottomSheet<void>(
      context: context,
      useRootNavigator: true,
      showDragHandle: true,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (sheetContext) => Consumer(
        builder: (context, ref, child) {
          final savedKeys = ref
                  .watch(watchlistProvider)
                  .valueOrNull
                  ?.map((item) => item.uniqueKey)
                  .toSet() ??
              initialSavedKeys;
          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: 0.82,
            minChildSize: 0.55,
            maxChildSize: 0.95,
            builder: (context, scrollController) => Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
                  child: Text(
                    '“$_query” 전체 결과 ${result.total}개',
                    key: const Key('all-search-results-title'),
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                const Divider(height: 1),
                Expanded(
                  child: ListView.separated(
                    controller: scrollController,
                    padding: const EdgeInsets.fromLTRB(12, 8, 12, 24),
                    itemCount: result.items.length,
                    separatorBuilder: (_, __) => const Divider(height: 1),
                    itemBuilder: (context, index) => _InstrumentTile(
                      item: result.items[index],
                      isSaved:
                          savedKeys.contains(result.items[index].uniqueKey),
                      onToggle: () => ref
                          .read(watchlistProvider.notifier)
                          .toggle(result.items[index]),
                      onTap: () {
                        Navigator.pop(sheetContext);
                        context.push(
                          '/stocks/${result.items[index].market}/${result.items[index].symbol}',
                        );
                      },
                    ),
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _SearchPreview extends StatelessWidget {
  const _SearchPreview({
    required this.query,
    required this.result,
    required this.onOpen,
    required this.savedKeys,
    required this.onToggle,
  });

  final String query;
  final InstrumentSearchResult result;
  final ValueChanged<InstrumentSearchResult> onOpen;
  final Set<String> savedKeys;
  final ValueChanged<InstrumentSummary> onToggle;

  @override
  Widget build(BuildContext context) {
    if (result.items.isEmpty) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 56),
        child: Column(
          children: [
            const Icon(Icons.search_off, size: 42),
            const SizedBox(height: 12),
            Text('“$query” 검색 결과가 없습니다'),
          ],
        ),
      );
    }
    final preview = result.items.take(5).toList();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '검색 결과 ${result.total}개',
          style: Theme.of(context).textTheme.titleMedium,
        ),
        const SizedBox(height: 8),
        Card(
          child: Column(
            children: [
              for (var index = 0; index < preview.length; index++) ...[
                _InstrumentTile(
                  item: preview[index],
                  isSaved: savedKeys.contains(preview[index].uniqueKey),
                  onToggle: () => onToggle(preview[index]),
                  onTap: () => context.push(
                    '/stocks/${preview[index].market}/${preview[index].symbol}',
                  ),
                ),
                if (index != preview.length - 1) const Divider(height: 1),
              ],
            ],
          ),
        ),
        if (result.total > preview.length) ...[
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              key: const Key('open-all-search-results'),
              onPressed: () => onOpen(result),
              icon: const Icon(Icons.unfold_more),
              label: Text('전체 결과 ${result.total}개 더보기'),
            ),
          ),
        ],
      ],
    );
  }
}

class _InstrumentTile extends StatelessWidget {
  const _InstrumentTile({
    required this.item,
    required this.onTap,
    required this.isSaved,
    required this.onToggle,
  });
  final InstrumentSummary item;
  final VoidCallback onTap;
  final bool isSaved;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) => ListTile(
        minTileHeight: 66,
        onTap: onTap,
        title: Text(
          item.name,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
        subtitle: Text('${item.symbol} · ${item.exchange}'),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (item.theme?.isNotEmpty == true)
              Chip(
                visualDensity: VisualDensity.compact,
                label: Text(item.theme!),
              ),
            IconButton(
              tooltip: isSaved ? '관심종목에서 제거' : '관심종목에 추가',
              onPressed: onToggle,
              icon: Icon(isSaved ? Icons.star : Icons.star_outline),
              color: isSaved ? Theme.of(context).colorScheme.primary : null,
            ),
            const Icon(Icons.chevron_right),
          ],
        ),
      );
}

class _SavedWatchlist extends StatelessWidget {
  const _SavedWatchlist({required this.items, required this.onToggle});

  final List<InstrumentSummary> items;
  final ValueChanged<InstrumentSummary> onToggle;

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('내 관심종목 ${items.length}개',
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          Card(
            child: Column(
              children: [
                for (var index = 0; index < items.length; index++) ...[
                  _InstrumentTile(
                    item: items[index],
                    isSaved: true,
                    onToggle: () => onToggle(items[index]),
                    onTap: () => context.push(
                      '/stocks/${items[index].market}/${items[index].symbol}',
                    ),
                  ),
                  if (index != items.length - 1) const Divider(height: 1),
                ],
              ],
            ),
          ),
        ],
      );
}

class _WatchlistEmptyState extends StatelessWidget {
  const _WatchlistEmptyState();

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 52),
        child: Column(
          children: [
            Icon(
              Icons.star_outline,
              size: 48,
              color: Theme.of(context).colorScheme.primary,
            ),
            const SizedBox(height: 16),
            Text('관심종목을 찾아보세요', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            Text(
              '종목명이나 코드를 검색하면 처음 5개를 보여드리고,\n나머지는 더보기에서 한 번에 확인할 수 있어요.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
        ),
      );
}
