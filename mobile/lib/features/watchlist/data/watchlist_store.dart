import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:toss_stock_screener/features/watchlist/data/market_discovery_repository.dart';

const _watchlistStorageKey = 'mobile_watchlist_v1';

class WatchlistStore {
  const WatchlistStore(this.storage);

  final FlutterSecureStorage storage;

  Future<List<InstrumentSummary>> readAll() async {
    final raw = await storage.read(key: _watchlistStorageKey);
    if (raw == null || raw.isEmpty) return const [];
    final values = jsonDecode(raw) as List<dynamic>;
    return values
        .map(
          (value) => InstrumentSummary.fromJson(
            Map<String, dynamic>.from(value as Map),
          ),
        )
        .toList();
  }

  Future<void> writeAll(List<InstrumentSummary> items) => storage.write(
        key: _watchlistStorageKey,
        value: jsonEncode(items.map((item) => item.toJson()).toList()),
      );
}

final watchlistStoreProvider = Provider(
  (ref) => const WatchlistStore(FlutterSecureStorage()),
);

class WatchlistController extends AsyncNotifier<List<InstrumentSummary>> {
  @override
  Future<List<InstrumentSummary>> build() =>
      ref.read(watchlistStoreProvider).readAll();

  Future<void> toggle(InstrumentSummary item) async {
    final previous = state.valueOrNull ?? const <InstrumentSummary>[];
    final next = previous.any((value) => value.uniqueKey == item.uniqueKey)
        ? previous.where((value) => value.uniqueKey != item.uniqueKey).toList()
        : [...previous, item];
    state = AsyncData(next);
    try {
      await ref.read(watchlistStoreProvider).writeAll(next);
    } catch (error, stackTrace) {
      state = AsyncData(previous);
      Error.throwWithStackTrace(error, stackTrace);
    }
  }
}

final watchlistProvider =
    AsyncNotifierProvider<WatchlistController, List<InstrumentSummary>>(
  WatchlistController.new,
);
