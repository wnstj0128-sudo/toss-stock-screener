import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';

abstract class ScreenerRepositoryBase {
  Future<ScreenerResult> run(
    ScreenerRequest request, {
    CancelToken? cancelToken,
  });
  Future<List<ScreenerPreset>> fetchPresets();
  Future<List<ConditionCatalogItem>> fetchConditionCatalog();
}

class ScreenerRepository implements ScreenerRepositoryBase {
  const ScreenerRepository(this.dio);
  final Dio dio;

  @override
  Future<ScreenerResult> run(
    ScreenerRequest request, {
    CancelToken? cancelToken,
  }) async {
    final response = await dio.post<Map<String, dynamic>>(
      '/mobile/screener/run',
      data: request.toJson(),
      cancelToken: cancelToken,
    );
    return ScreenerResult.fromJson(response.data!);
  }

  @override
  Future<List<ScreenerPreset>> fetchPresets() async {
    final response = await dio.get<List<dynamic>>('/mobile/screener/presets');
    return response.data!
        .map(
          (item) =>
              ScreenerPreset.fromJson(Map<String, dynamic>.from(item as Map)),
        )
        .toList();
  }

  @override
  Future<List<ConditionCatalogItem>> fetchConditionCatalog() async {
    final response = await dio.get<Map<String, dynamic>>(
      '/mobile/screener/conditions',
    );
    return (response.data!['items'] as List<dynamic>)
        .map(
          (item) => ConditionCatalogItem.fromJson(
            Map<String, dynamic>.from(item as Map),
          ),
        )
        .toList();
  }
}

final screenerRepositoryProvider = Provider<ScreenerRepositoryBase>(
  (ref) => ScreenerRepository(ref.watch(dioProvider)),
);

final screenerPresetsProvider =
    FutureProvider.autoDispose<List<ScreenerPreset>>(
  (ref) => ref.watch(screenerRepositoryProvider).fetchPresets(),
);

final screenerConditionCatalogProvider =
    FutureProvider.autoDispose<List<ConditionCatalogItem>>(
  (ref) => ref.watch(screenerRepositoryProvider).fetchConditionCatalog(),
);
