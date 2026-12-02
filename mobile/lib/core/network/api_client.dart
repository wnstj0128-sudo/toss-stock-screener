import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/core/config/app_config.dart';

final dioProvider = Provider<Dio>((ref) {
  return Dio(
    BaseOptions(
      baseUrl: AppConfig.apiBaseUrl,
      connectTimeout: const Duration(seconds: 5),
      receiveTimeout: const Duration(seconds: 15),
      headers: const {'Accept': 'application/json'},
    ),
  );
});

String userMessageFor(Object error) {
  if (error is DioException) {
    if (error.type == DioExceptionType.connectionError ||
        error.type == DioExceptionType.connectionTimeout) {
      return '데이터를 불러올 수 없습니다. 데이터 서버가 실행 중인지 확인한 후 다시 시도해 주세요.';
    }
    if (error.response?.statusCode == 429) {
      return '요청이 많아 잠시 기다리고 있습니다. 잠시 후 다시 시도해 주세요.';
    }
    if (error.response?.statusCode == 422) {
      return '검색 조건을 확인해 주세요. 조건은 하나 이상 필요합니다.';
    }
  }
  return '요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.';
}
