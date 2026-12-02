import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/core/settings/app_preferences.dart';

class InstrumentSummary {
  const InstrumentSummary({
    required this.market,
    required this.exchange,
    required this.symbol,
    required this.name,
    required this.currency,
    this.sector,
    this.theme,
    this.lastPrice,
    this.changePct,
    this.tradingValue,
    this.dataDate,
    this.isFinal,
  });

  factory InstrumentSummary.fromJson(Map<String, dynamic> json) =>
      InstrumentSummary(
        market: json['market'] as String,
        exchange: json['exchange'] as String,
        symbol: json['symbol'] as String,
        name: json['name'] as String,
        currency: json['currency'] as String,
        sector: json['sector'] as String?,
        theme: json['theme'] as String?,
        lastPrice: (json['last_price'] as num?)?.toDouble(),
        changePct: (json['change_pct'] as num?)?.toDouble(),
        tradingValue: (json['trading_value'] as num?)?.toDouble(),
        dataDate: json['data_date'] == null
            ? null
            : DateTime.tryParse(json['data_date'] as String),
        isFinal: json['is_final'] as bool?,
      );

  Map<String, dynamic> toJson() => {
        'market': market,
        'exchange': exchange,
        'symbol': symbol,
        'name': name,
        'currency': currency,
        'sector': sector,
        'theme': theme,
        'last_price': lastPrice,
        'change_pct': changePct,
        'trading_value': tradingValue,
        'data_date': dataDate?.toIso8601String(),
        'is_final': isFinal,
      };

  final String market;
  final String exchange;
  final String symbol;
  final String name;
  final String currency;
  final String? sector;
  final String? theme;
  final double? lastPrice;
  final double? changePct;
  final double? tradingValue;
  final DateTime? dataDate;
  final bool? isFinal;

  String get uniqueKey => '$market|$exchange|$symbol';
}

class MarketThemeSummary {
  const MarketThemeSummary({
    required this.name,
    required this.instrumentCount,
    required this.totalTradingValue,
    required this.averageChangePct,
  });

  factory MarketThemeSummary.fromJson(Map<String, dynamic> json) =>
      MarketThemeSummary(
        name: json['name'] as String,
        instrumentCount: json['instrument_count'] as int,
        totalTradingValue: (json['total_trading_value'] as num).toDouble(),
        averageChangePct: (json['average_change_pct'] as num).toDouble(),
      );

  final String name;
  final int instrumentCount;
  final double totalTradingValue;
  final double averageChangePct;
}

class MarketDiscovery {
  const MarketDiscovery({
    required this.market,
    required this.themes,
    required this.attentionItems,
    required this.methodology,
    required this.dataStatus,
  });

  factory MarketDiscovery.fromJson(Map<String, dynamic> json) =>
      MarketDiscovery(
        market: json['market'] as String,
        themes: (json['themes'] as List<dynamic>)
            .map((item) => MarketThemeSummary.fromJson(
                Map<String, dynamic>.from(item as Map)))
            .toList(),
        attentionItems: (json['attention_items'] as List<dynamic>)
            .map((item) => InstrumentSummary.fromJson(
                Map<String, dynamic>.from(item as Map)))
            .toList(),
        methodology: json['methodology'] as String,
        dataStatus: json['data_status'] as String,
      );

  final String market;
  final List<MarketThemeSummary> themes;
  final List<InstrumentSummary> attentionItems;
  final String methodology;
  final String dataStatus;
}

class InstrumentSearchResult {
  const InstrumentSearchResult({required this.items, required this.total});
  final List<InstrumentSummary> items;
  final int total;
}

class MarketDiscoveryRepository {
  const MarketDiscoveryRepository(this.dio);
  final Dio dio;

  Future<MarketDiscovery> fetchDiscovery({String market = 'KR'}) async {
    final response = await dio.get<Map<String, dynamic>>(
      '/mobile/market/discovery',
      queryParameters: {'market': market, 'limit': 6},
    );
    return MarketDiscovery.fromJson(response.data!);
  }

  Future<InstrumentSearchResult> searchAll(
    String query, {
    String market = 'KR',
  }) async {
    if (query.trim().isEmpty) {
      return const InstrumentSearchResult(items: [], total: 0);
    }
    const pageSize = 100;
    var page = 1;
    var total = 0;
    var hasNext = true;
    final unique = <String, InstrumentSummary>{};
    while (hasNext) {
      final response = await dio.get<Map<String, dynamic>>(
        '/instruments',
        queryParameters: {
          'market': market,
          'query': query.trim(),
          'page': page,
          'page_size': pageSize,
        },
      );
      final data = response.data!;
      total = data['total'] as int;
      for (final raw in data['items'] as List<dynamic>) {
        final item = InstrumentSummary.fromJson(
          Map<String, dynamic>.from(raw as Map),
        );
        unique['${item.market}|${item.exchange}|${item.symbol}'] = item;
      }
      hasNext = data['has_next'] as bool;
      page += 1;
    }
    return InstrumentSearchResult(items: unique.values.toList(), total: total);
  }
}

final marketDiscoveryRepositoryProvider = Provider(
  (ref) => MarketDiscoveryRepository(ref.watch(dioProvider)),
);

final marketDiscoveryProvider = FutureProvider.autoDispose<MarketDiscovery>(
  (ref) => ref.watch(marketDiscoveryRepositoryProvider).fetchDiscovery(
        market: ref.watch(defaultMarketProvider),
      ),
);

final instrumentSearchProvider = FutureProvider.autoDispose
    .family<InstrumentSearchResult, String>((ref, query) {
  return ref.watch(marketDiscoveryRepositoryProvider).searchAll(
        query,
        market: ref.watch(defaultMarketProvider),
      );
});
