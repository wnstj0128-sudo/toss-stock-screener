import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/core/network/api_client.dart';

void main() {
  test('연결 오류 사용자 문구에 서버 URL이나 Dio 원문을 노출하지 않는다', () {
    final error = DioException(
      requestOptions:
          RequestOptions(path: 'http://10.0.2.2:8000/api/v1/secret'),
      type: DioExceptionType.connectionError,
      error: const FormatException('internal stack'),
    );
    final message = userMessageFor(error);
    expect(message, contains('데이터를 불러올 수 없습니다'));
    expect(message, isNot(contains('http://')));
    expect(message, isNot(contains('DioException')));
    expect(message, isNot(contains('internal stack')));
  });
}
