import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/core/widgets/async_views.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_controller.dart';

final savedScreenersProvider =
    FutureProvider.autoDispose<List<Map<String, dynamic>>>((ref) async {
  final response = await ref
      .watch(dioProvider)
      .get<List<dynamic>>('/mobile/saved-screeners');
  return response.data!.cast<Map<String, dynamic>>();
});

class SavedScreenersScreen extends ConsumerWidget {
  const SavedScreenersScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final screeners = ref.watch(savedScreenersProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('저장검색')),
      body: screeners.when(
        loading: () => const SkeletonList(),
        error: (error, stack) => FriendlyErrorView(
          message: userMessageFor(error),
          onRetry: () => ref.invalidate(savedScreenersProvider),
        ),
        data: (items) => RefreshIndicator(
          onRefresh: () async {
            ref.invalidate(savedScreenersProvider);
            await ref.read(savedScreenersProvider.future);
          },
          child: ListView.builder(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
            itemCount: items.length,
            itemBuilder: (context, index) => Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: _SavedCard(item: items[index]),
            ),
          ),
        ),
      ),
    );
  }
}

class _SavedCard extends ConsumerWidget {
  const _SavedCard({required this.item});
  final Map<String, dynamic> item;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final lastRun =
        item['last_run_at'] == null ? '아직 실행하지 않음' : '${item['last_run_at']}';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  item['is_favorite'] == true
                      ? Icons.star
                      : Icons.bookmark_outline,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    '${item['name']}',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
                if (item['is_template'] == true) const Chip(label: Text('기본')),
              ],
            ),
            const SizedBox(height: 8),
            Text('${item['description'] ?? '사용자 정의 조건'}'),
            const SizedBox(height: 8),
            Text(
              '$lastRun · 결과 ${item['result_count'] ?? 0}개',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 6,
              children: [
                FilledButton.tonalIcon(
                  onPressed: () => _run(context, ref),
                  icon: const Icon(Icons.play_arrow),
                  label: const Text('실행'),
                ),
                IconButton(
                  tooltip: '수정',
                  onPressed: () {},
                  icon: const Icon(Icons.edit_outlined),
                ),
                IconButton(
                  tooltip: '복제',
                  onPressed: () => _clone(ref),
                  icon: const Icon(Icons.copy_outlined),
                ),
                IconButton(
                  tooltip: '삭제',
                  onPressed: () => _delete(context, ref),
                  icon: const Icon(Icons.delete_outline),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _run(BuildContext context, WidgetRef ref) async {
    try {
      final response = await ref.read(dioProvider).post<Map<String, dynamic>>(
          '/mobile/saved-screeners/${item['id']}/run');
      final result = ScreenerResult.fromJson(response.data!);
      final request = item['condition_json'] as Map<String, dynamic>;
      final markets = (request['markets'] as List<dynamic>).cast<String>();
      ref
          .read(screenerControllerProvider.notifier)
          .loadResult(markets: markets, result: result);
      if (context.mounted) {
        context.push('/screener/results');
      }
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(userMessageFor(error))));
      }
    }
  }

  Future<void> _clone(WidgetRef ref) async {
    await ref
        .read(dioProvider)
        .post<void>('/mobile/saved-screeners/${item['id']}/clone');
    ref.invalidate(savedScreenersProvider);
  }

  Future<void> _delete(BuildContext context, WidgetRef ref) async {
    if (item['is_template'] == true) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('기본 템플릿은 삭제하지 않습니다.')));
      return;
    }
    await ref
        .read(dioProvider)
        .delete<void>('/mobile/saved-screeners/${item['id']}');
    ref.invalidate(savedScreenersProvider);
  }
}
