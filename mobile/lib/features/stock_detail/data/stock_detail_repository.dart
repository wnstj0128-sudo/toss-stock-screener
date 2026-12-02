import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';

typedef StockKey = ({String market, String symbol});
typedef StockRangeKey = ({String market, String symbol, String range});

abstract class StockDetailRepositoryBase {
  Future<Map<String, dynamic>> getDetail(StockKey key);
  Future<CandleSeries> getCandles(StockRangeKey key);
  Future<StockQuote> getQuote(StockKey key);
}

class StockDetailRepository implements StockDetailRepositoryBase {
  const StockDetailRepository(this.dio);
  final Dio dio;

  @override
  Future<Map<String, dynamic>> getDetail(StockKey key) async {
    final response = await dio.get<Map<String, dynamic>>(
      '/stocks/${key.market}/${key.symbol}',
    );
    return response.data!;
  }

  @override
  Future<CandleSeries> getCandles(StockRangeKey key) async {
    final response = await dio.get<Map<String, dynamic>>(
      '/mobile/stocks/${key.market}/${key.symbol}/candles',
      queryParameters: {'interval': '1d', 'range': key.range},
    );
    return CandleSeries.fromJson(response.data!);
  }

  @override
  Future<StockQuote> getQuote(StockKey key) async {
    final response = await dio.get<Map<String, dynamic>>(
      '/mobile/stocks/${key.market}/${key.symbol}/quote',
    );
    return StockQuote.fromJson(response.data!);
  }
}

final stockDetailRepositoryProvider = Provider<StockDetailRepositoryBase>(
  (ref) => StockDetailRepository(ref.watch(dioProvider)),
);

final stockDetailProvider =
    FutureProvider.autoDispose.family<Map<String, dynamic>, StockKey>(
  (ref, key) => ref.watch(stockDetailRepositoryProvider).getDetail(key),
);

final stockCandlesProvider =
    FutureProvider.autoDispose.family<CandleSeries, StockRangeKey>(
  (ref, key) => ref.watch(stockDetailRepositoryProvider).getCandles(key),
);
