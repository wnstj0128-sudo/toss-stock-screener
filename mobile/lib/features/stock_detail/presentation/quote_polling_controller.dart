import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/features/stock_detail/data/stock_detail_repository.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';

class QuotePollingController extends StateNotifier<AsyncValue<StockQuote>> {
  QuotePollingController(
    this.repository,
    this.key, {
    this.interval = const Duration(seconds: 5),
  }) : super(const AsyncValue.loading());

  final StockDetailRepositoryBase repository;
  final StockKey key;
  final Duration interval;
  Timer? _timer;
  bool _requestInFlight = false;
  bool _isDisposed = false;
  bool _paused = true;
  int _failures = 0;

  bool get hasActiveTimer => _timer?.isActive ?? false;

  Future<void> start() async {
    _paused = false;
    _timer?.cancel();
    await _load();
  }

  void pause() {
    _paused = true;
    _timer?.cancel();
    _timer = null;
  }

  void resume() {
    if (!_isDisposed && !hasActiveTimer) {
      _paused = false;
      start();
    }
  }

  Future<void> _load() async {
    if (_isDisposed || _requestInFlight) return;
    _requestInFlight = true;
    try {
      final quote = await repository.getQuote(key);
      if (_isDisposed) return;
      state = AsyncValue.data(quote);
      _failures = 0;
      if (!_paused) {
        _schedule(
          quote.isMarketOpen ? interval : const Duration(seconds: 30),
        );
      }
    } catch (error, stackTrace) {
      if (_isDisposed) return;
      state = AsyncValue.error(error, stackTrace);
      _failures += 1;
      final seconds = (interval.inSeconds * (1 << (_failures.clamp(1, 3) - 1)))
          .clamp(5, 30);
      if (!_paused) _schedule(Duration(seconds: seconds));
    } finally {
      _requestInFlight = false;
    }
  }

  void _schedule(Duration delay) {
    if (_paused || _isDisposed) return;
    _timer?.cancel();
    _timer = Timer(delay, _load);
  }

  @override
  void dispose() {
    _isDisposed = true;
    pause();
    super.dispose();
  }
}

final stockQuoteProvider = StateNotifierProvider.autoDispose
    .family<QuotePollingController, AsyncValue<StockQuote>, StockKey>((
  ref,
  key,
) {
  final controller = QuotePollingController(
    ref.watch(stockDetailRepositoryProvider),
    key,
  );
  ref.onDispose(controller.pause);
  return controller;
});
