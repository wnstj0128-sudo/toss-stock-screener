import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:toss_stock_screener/features/watchlist/data/market_discovery_repository.dart';
import 'package:toss_stock_screener/features/watchlist/data/watchlist_store.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('관심종목은 앱 전용 로컬 저장소에 저장하고 복원한다', () async {
    FlutterSecureStorage.setMockInitialValues({});
    const store = WatchlistStore(FlutterSecureStorage());
    const item = InstrumentSummary(
      market: 'KR',
      exchange: 'KOSPI',
      symbol: '005930',
      name: '삼성전자',
      currency: 'KRW',
    );

    await store.writeAll(const [item]);
    final restored = await store.readAll();

    expect(restored, hasLength(1));
    expect(restored.single.uniqueKey, 'KR|KOSPI|005930');
    expect(restored.single.name, '삼성전자');
  });
}
