import 'package:flutter/material.dart';

class FriendlyErrorView extends StatelessWidget {
  const FriendlyErrorView({required this.message, this.onRetry, super.key});
  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off_outlined, size: 48),
              const SizedBox(height: 16),
              Text(message, textAlign: TextAlign.center),
              if (onRetry != null) ...[
                const SizedBox(height: 16),
                FilledButton.tonal(
                    onPressed: onRetry, child: const Text('다시 시도')),
              ],
            ],
          ),
        ),
      );
}

class EmptyResultView extends StatelessWidget {
  const EmptyResultView({super.key});

  @override
  Widget build(BuildContext context) => const Center(
        child: Padding(
          padding: EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.manage_search_outlined, size: 48),
              SizedBox(height: 16),
              Text('조건에 맞는 종목이 없습니다', style: TextStyle(fontSize: 18)),
              SizedBox(height: 8),
              Text('조건 범위를 조금 넓혀 다시 검색해 보세요.'),
            ],
          ),
        ),
      );
}

class SkeletonList extends StatelessWidget {
  const SkeletonList({super.key});

  @override
  Widget build(BuildContext context) => ListView.builder(
        padding: const EdgeInsets.all(20),
        itemCount: 5,
        itemBuilder: (context, index) => AnimatedContainer(
          duration: const Duration(milliseconds: 400),
          height: 150,
          margin: const EdgeInsets.only(bottom: 12),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            borderRadius: BorderRadius.circular(20),
          ),
        ),
      );
}
