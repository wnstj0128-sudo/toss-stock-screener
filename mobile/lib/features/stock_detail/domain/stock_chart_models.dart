import 'package:equatable/equatable.dart';

class StockCandle extends Equatable {
  const StockCandle({
    required this.date,
    required this.open,
    required this.high,
    required this.low,
    required this.close,
    required this.volume,
    this.ma5,
    this.ma20,
    this.ma60,
    this.ma120,
    this.isFinal = true,
  });

  factory StockCandle.fromJson(Map<String, dynamic> json) => StockCandle(
        date: DateTime.parse(json['date'] as String),
        open: (json['open'] as num).toDouble(),
        high: (json['high'] as num).toDouble(),
        low: (json['low'] as num).toDouble(),
        close: (json['close'] as num).toDouble(),
        volume: (json['volume'] as num).toDouble(),
        ma5: (json['ma5'] as num?)?.toDouble(),
        ma20: (json['ma20'] as num?)?.toDouble(),
        ma60: (json['ma60'] as num?)?.toDouble(),
        ma120: (json['ma120'] as num?)?.toDouble(),
        isFinal: json['is_final'] as bool? ?? true,
      );

  final DateTime date;
  final double open;
  final double high;
  final double low;
  final double close;
  final double volume;
  final double? ma5;
  final double? ma20;
  final double? ma60;
  final double? ma120;
  final bool isFinal;

  StockCandle mergeOhlcv(StockCandle update) => StockCandle(
        date: update.date,
        open: update.open,
        high: update.high,
        low: update.low,
        close: update.close,
        volume: update.volume,
        ma5: update.ma5 ?? ma5,
        ma20: update.ma20 ?? ma20,
        ma60: update.ma60 ?? ma60,
        ma120: update.ma120 ?? ma120,
        isFinal: update.isFinal,
      );

  @override
  List<Object?> get props => [date, open, high, low, close, volume, isFinal];
}

List<StockCandle> mergeCurrentCandle(
  List<StockCandle> candles,
  StockCandle update,
) {
  if (candles.isEmpty) return [update];
  final result = List<StockCandle>.from(candles);
  final comparison = update.date.compareTo(result.last.date);
  if (comparison == 0) {
    result[result.length - 1] = result.last.mergeOhlcv(update);
  } else if (comparison > 0) {
    result.add(update);
  }
  return result;
}

class ChartSignal extends Equatable {
  const ChartSignal({
    required this.date,
    required this.type,
    required this.label,
    required this.isConfirmed,
    this.direction,
    this.distancePct,
    this.volumeRatio,
  });

  factory ChartSignal.fromJson(Map<String, dynamic> json) => ChartSignal(
        date: DateTime.parse(json['date'] as String),
        type: json['type'] as String? ?? 'signal',
        label: json['label'] as String? ?? '신호',
        direction: json['direction'] as String?,
        distancePct: (json['distance_pct'] as num?)?.toDouble(),
        volumeRatio: (json['volume_ratio'] as num?)?.toDouble(),
        isConfirmed: json['is_confirmed'] as bool? ?? true,
      );

  final DateTime date;
  final String type;
  final String label;
  final String? direction;
  final double? distancePct;
  final double? volumeRatio;
  final bool isConfirmed;

  @override
  List<Object?> get props => [date, type, label, direction, isConfirmed];
}

class CandleSeries extends Equatable {
  const CandleSeries({
    required this.candles,
    required this.signals,
    required this.interval,
    required this.range,
    required this.isMarketOpen,
    this.nextBefore,
  });

  factory CandleSeries.fromJson(Map<String, dynamic> json) => CandleSeries(
        candles: (json['candles'] as List<dynamic>? ?? const [])
            .map(
              (value) =>
                  StockCandle.fromJson(Map<String, dynamic>.from(value as Map)),
            )
            .toList(),
        signals: (json['signals'] as List<dynamic>? ?? const [])
            .map(
              (value) =>
                  ChartSignal.fromJson(Map<String, dynamic>.from(value as Map)),
            )
            .toList(),
        interval: json['interval'] as String? ?? '1d',
        range: json['range'] as String? ?? '6m',
        isMarketOpen: json['is_market_open'] as bool? ?? false,
        nextBefore: json['next_before'] == null
            ? null
            : DateTime.parse(json['next_before'] as String),
      );

  final List<StockCandle> candles;
  final List<ChartSignal> signals;
  final String interval;
  final String range;
  final bool isMarketOpen;
  final DateTime? nextBefore;

  @override
  List<Object?> get props => [candles, signals, interval, range, isMarketOpen];
}

class StockQuote extends Equatable {
  const StockQuote({
    required this.lastPrice,
    required this.previousClose,
    required this.change,
    required this.changePct,
    required this.timestamp,
    required this.marketStatus,
    required this.dataStatus,
    required this.currentCandle,
  });

  factory StockQuote.fromJson(Map<String, dynamic> json) => StockQuote(
        lastPrice: (json['last_price'] as num).toDouble(),
        previousClose: (json['previous_close'] as num?)?.toDouble(),
        change: (json['change'] as num?)?.toDouble(),
        changePct: (json['change_pct'] as num?)?.toDouble(),
        timestamp: DateTime.parse(json['timestamp'] as String),
        marketStatus: json['market_status'] as String,
        dataStatus: json['data_status'] as String? ?? 'DELAYED',
        currentCandle: json['current_candle'] == null
            ? null
            : StockCandle.fromJson(
                Map<String, dynamic>.from(json['current_candle'] as Map),
              ),
      );

  final double lastPrice;
  final double? previousClose;
  final double? change;
  final double? changePct;
  final DateTime timestamp;
  final String marketStatus;
  final String dataStatus;
  final StockCandle? currentCandle;

  bool get isMarketOpen => marketStatus == 'OPEN';

  @override
  List<Object?> get props => [lastPrice, timestamp, marketStatus, dataStatus];
}
