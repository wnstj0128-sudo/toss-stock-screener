import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/core/settings/app_preferences.dart';
import 'package:toss_stock_screener/features/home/presentation/home_screen.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dark = ref.watch(darkModeProvider);
    final market = ref.watch(defaultMarketProvider);
    final health = ref.watch(healthProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('설정')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
        children: [
          Text('데이터 연결', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: health.when(
                loading: () => const SizedBox.square(
                  dimension: 22,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                error: (_, __) => Icon(
                  Icons.cloud_off_outlined,
                  color: Theme.of(context).colorScheme.error,
                ),
                data: (data) => Icon(
                  data['status'] == 'ok'
                      ? Icons.cloud_done_outlined
                      : Icons.cloud_sync_outlined,
                  color: data['status'] == 'ok'
                      ? Theme.of(context).colorScheme.primary
                      : Theme.of(context).colorScheme.tertiary,
                ),
              ),
              title: Text(
                health.when(
                  loading: () => '데이터 서버 확인 중',
                  error: (_, __) => '데이터 서버 연결 안 됨',
                  data: (data) =>
                      data['status'] == 'ok' ? '데이터 서버 연결됨' : '일부 데이터 갱신 지연',
                ),
              ),
              subtitle: Text(
                health.when(
                  loading: () => '연결 상태를 확인하고 있습니다.',
                  error: (_, __) => '네트워크를 확인한 뒤 다시 시도해 주세요.',
                  data: (data) => data['status'] == 'ok'
                      ? '시세와 조건검색 데이터를 정상적으로 받을 수 있습니다.'
                      : '저장된 최신 시세로 조회하며 일부 실시간 정보는 제한될 수 있습니다.',
                ),
              ),
              trailing: IconButton(
                tooltip: '연결 상태 새로고침',
                onPressed: () => ref.invalidate(healthProvider),
                icon: const Icon(Icons.refresh),
              ),
            ),
          ),
          const Divider(height: 40),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('다크 모드'),
            value: dark,
            onChanged: (value) =>
                ref.read(darkModeProvider.notifier).state = value,
          ),
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('기본 시장'),
            trailing: DropdownButton<String>(
              value: market,
              items: const [
                DropdownMenuItem(value: 'KR', child: Text('한국')),
                DropdownMenuItem(value: 'US', child: Text('미국')),
              ],
              onChanged: (value) =>
                  ref.read(defaultMarketProvider.notifier).state = value!,
            ),
          ),
          const Divider(height: 40),
          const ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text('Stock Screener'),
            subtitle: Text('0.1.0 · 주문 기능 없음 · 투자 분석 전용'),
          ),
        ],
      ),
    );
  }
}
