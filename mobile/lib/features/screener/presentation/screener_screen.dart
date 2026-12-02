import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/features/saved_screeners/presentation/saved_screeners_screen.dart';
import 'package:toss_stock_screener/features/screener/data/screener_repository.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/condition_editor_sheet.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_controller.dart';

class ScreenerScreen extends ConsumerWidget {
  const ScreenerScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(screenerControllerProvider);
    final controller = ref.read(screenerControllerProvider.notifier);
    return Scaffold(
      appBar: AppBar(
        title: const Text('조건검색'),
        actions: [
          IconButton(
            tooltip: '저장한 조건',
            onPressed: () => context.push('/saved'),
            icon: const Icon(Icons.bookmarks_outlined),
          ),
          TextButton(onPressed: controller.reset, child: const Text('초기화')),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 150),
        children: [
          Text('시장', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 10),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'KR', label: Text('한국')),
              ButtonSegment(value: 'US', label: Text('미국')),
              ButtonSegment(value: 'ALL', label: Text('전체')),
            ],
            selected: {state.markets.length == 2 ? 'ALL' : state.markets.first},
            onSelectionChanged: (value) {
              final selected = value.first;
              controller.setMarkets(
                selected == 'ALL' ? ['KR', 'US'] : [selected],
              );
            },
          ),
          const SizedBox(height: 24),
          Text('조건 조합', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 10),
          SegmentedButton<String>(
            key: const Key('condition-logic'),
            segments: const [
              ButtonSegment(value: 'AND', label: Text('모두 충족')),
              ButtonSegment(value: 'OR', label: Text('하나라도 충족')),
            ],
            selected: {state.logic},
            onSelectionChanged: (value) => controller.setLogic(value.first),
          ),
          const SizedBox(height: 20),
          Row(
            children: [
              Expanded(
                child: Text('빠른 조건검색',
                    style: Theme.of(context).textTheme.titleMedium),
              ),
              const Tooltip(
                message: '실제 공통 조건 엔진에서 평가하는 프리셋입니다.',
                child: Icon(Icons.info_outline, size: 18),
              ),
            ],
          ),
          const SizedBox(height: 10),
          ref.watch(screenerPresetsProvider).when(
                loading: () => const LinearProgressIndicator(),
                error: (error, stack) => TextButton.icon(
                  onPressed: () => ref.invalidate(screenerPresetsProvider),
                  icon: const Icon(Icons.refresh),
                  label: const Text('빠른 조건을 다시 불러오기'),
                ),
                data: (items) => Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final preset in items.where(
                      (item) => item.isCore && item.supported,
                    ))
                      FilterChip(
                        key: ValueKey('quick-filter-${preset.key}'),
                        selected: state.selectedPreset?.key == preset.key,
                        avatar: Icon(
                          _presetIcon(preset.category),
                          size: 18,
                        ),
                        label: Text(preset.name),
                        onSelected: (_) => controller.applyPreset(preset),
                      ),
                  ],
                ),
              ),
          if (state.selectedPreset != null) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.secondaryContainer,
                borderRadius: BorderRadius.circular(14),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(state.selectedPreset!.description),
                  const SizedBox(height: 6),
                  for (final line in state.selectedPreset!.conditionLines)
                    Text('• $line',
                        style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
          ],
          const SizedBox(height: 24),
          Row(
            children: [
              Expanded(child: Text('조건 ${state.conditions.length}개')),
              TextButton.icon(
                key: const Key('add-condition'),
                onPressed: () => _showConditionSheet(context, ref, controller),
                icon: const Icon(Icons.add),
                label: const Text('조건 추가'),
              ),
            ],
          ),
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 250),
            child: state.conditions.isEmpty
                ? const _NoConditions()
                : Column(
                    key: ValueKey(state.conditions.length),
                    children: [
                      for (var index = 0;
                          index < state.conditions.length;
                          index++)
                        _ConditionCard(
                          condition: state.conditions[index],
                          logic: state.logic,
                          onDelete: () => controller.removeCondition(index),
                        ),
                    ],
                  ),
          ),
          if (state.conditions.isNotEmpty) ...[
            const SizedBox(height: 20),
            Card(
              color: Theme.of(context).colorScheme.primaryContainer,
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Text(
                  '${state.markets.length == 2 ? '전체' : state.markets.first == 'KR' ? '한국' : '미국'} 주식 중\n'
                  '${state.conditions.map((item) => item.readableText).join(state.logic == 'AND' ? '\n그리고 ' : '\n또는 ')}',
                ),
              ),
            ),
          ],
        ],
      ),
      bottomSheet: SafeArea(
        minimum: const EdgeInsets.fromLTRB(20, 8, 20, 16),
        child: Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: state.conditions.isEmpty
                    ? null
                    : () => _saveDialog(context, ref, state),
                icon: const Icon(Icons.bookmark_add_outlined),
                label: const Text('조건 저장'),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: FilledButton.icon(
                onPressed: state.isLoading || state.conditions.isEmpty
                    ? null
                    : () async {
                        await controller.run();
                        if (context.mounted) context.push('/screener/results');
                      },
                icon: state.isLoading
                    ? const SizedBox.square(
                        dimension: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.search),
                label: const Text('검색 실행'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _showConditionSheet(
    BuildContext context,
    WidgetRef ref,
    ScreenerController controller,
  ) async {
    List<ConditionCatalogItem> catalog;
    try {
      catalog = await ref.read(screenerConditionCatalogProvider.future);
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(userMessageFor(error))),
        );
      }
      return;
    }
    if (!context.mounted) return;
    final selected = await showModalBottomSheet<ScreenerCondition>(
      context: context,
      useRootNavigator: true,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (context) => ConditionEditorSheet(catalog: catalog),
    );
    if (selected != null) controller.addCondition(selected);
  }

  Future<void> _saveDialog(
    BuildContext context,
    WidgetRef ref,
    ScreenerBuilderState state,
  ) async {
    final nameController = TextEditingController();
    final name = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('조건 저장'),
        content: TextField(
          controller: nameController,
          autofocus: true,
          decoration: const InputDecoration(labelText: '검색 이름'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () =>
                Navigator.pop(dialogContext, nameController.text.trim()),
            child: const Text('저장'),
          ),
        ],
      ),
    );
    nameController.dispose();
    if (name == null || name.isEmpty || !context.mounted) return;
    try {
      final request = ScreenerRequest(
        markets: state.markets,
        conditions: state.conditions,
        logic: state.logic,
      );
      await ref.read(dioProvider).post<void>(
        '/mobile/saved-screeners',
        data: {
          'name': name,
          'description': state.conditions
              .map((item) => item.readableText)
              .join(state.logic == 'AND' ? ' 그리고 ' : ' 또는 '),
          'market': state.markets.length == 2 ? 'ALL' : state.markets.first,
          'condition_json': request.toJson(),
          'sort_json': {
            'field': request.sortField,
            'direction': request.sortDirection,
          },
          'is_favorite': false,
        },
      );
      ref.invalidate(savedScreenersProvider);
      if (context.mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('조건검색을 저장했습니다.')));
      }
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(userMessageFor(error))));
      }
    }
  }
}

class _ConditionCard extends StatelessWidget {
  const _ConditionCard({
    required this.condition,
    required this.logic,
    required this.onDelete,
  });
  final ScreenerCondition condition;
  final String logic;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) => Card(
        key: const Key('condition-card'),
        margin: const EdgeInsets.only(bottom: 10),
        child: ListTile(
          leading: const CircleAvatar(child: Icon(Icons.tune, size: 18)),
          title: Text(condition.readableText),
          subtitle: Text(logic == 'AND' ? '모두 충족 조건' : '하나라도 충족 조건'),
          trailing: IconButton(
            key: const Key('delete-condition'),
            tooltip: '조건 삭제',
            onPressed: onDelete,
            icon: const Icon(Icons.close),
          ),
        ),
      );
}

class _NoConditions extends StatelessWidget {
  const _NoConditions();
  @override
  Widget build(BuildContext context) => Container(
        key: const Key('empty-conditions'),
        padding: const EdgeInsets.all(28),
        decoration: BoxDecoration(
          border:
              Border.all(color: Theme.of(context).colorScheme.outlineVariant),
          borderRadius: BorderRadius.circular(20),
        ),
        child: const Center(child: Text('빠른 조건을 선택하거나 조건을 추가해 주세요.')),
      );
}

IconData _presetIcon(String category) => switch (category) {
      'trend' => Icons.trending_up,
      'rebound' => Icons.replay,
      'breakout' => Icons.open_in_full,
      'volume' => Icons.bar_chart,
      _ => Icons.tune,
    };
