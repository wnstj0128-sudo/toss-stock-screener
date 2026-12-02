import 'package:equatable/equatable.dart';

abstract final class ConditionType {
  static const maCompare = 'ma_compare';
  static const maCross = 'ma_cross';
  static const volumeRatio = 'volume_ratio';
  static const marketCap = 'market_cap';
  static const closeVsMa = 'close_vs_ma';
  static const maAlignment = 'ma_alignment';
  static const maDistance = 'ma_distance';
  static const maSlope = 'ma_slope';
  static const price = 'price';
  static const changePct = 'change_pct';
  static const returnNDays = 'return_n_days';
  static const barMetric = 'bar_metric';
  static const volume = 'volume';
  static const volumeSurge = 'volume_surge';
  static const rsiRange = 'rsi_range';
  static const tradingValue = 'trading_value';
  static const macd = 'macd';
  static const macdCross = 'macd_cross';
  static const bollingerPosition = 'bollinger_position';
  static const candlePattern = 'candle_pattern';
  static const technicalMetric = 'technical_metric';
  static const trend = 'trend';
  static const name = 'name';
  static const symbol = 'symbol';
  static const exchange = 'exchange';
  static const sector = 'sector';
  static const theme = 'theme';
  static const instrumentType = 'instrument_type';
  static const market = 'market';
  static const isPreferred = 'is_preferred';
  static const isHalted = 'is_halted';
  static const pullback = 'pullback';
  static const boxBreakout = 'box_breakout';
  static const periodBreakout = 'period_breakout';
  static const oversoldRebound = 'oversold_rebound';
  static const maAlignmentStart = 'ma_alignment_start';
  static const volatilitySqueezeBreakout = 'volatility_squeeze_breakout';
  static const longBottomBreakout = 'long_bottom_breakout';
  static const volumePullback = 'volume_pullback';
  static const gapHold = 'gap_hold';
}

class ScreenerCondition extends Equatable {
  const ScreenerCondition({required this.type, required this.params});

  final String type;
  final Map<String, dynamic> params;

  factory ScreenerCondition.fromJson(Map<String, dynamic> json) =>
      ScreenerCondition(
        type: json['type'] as String,
        params: Map<String, dynamic>.from(json['params'] as Map? ?? const {}),
      );

  Map<String, dynamic> toJson() => {'type': type, 'params': params};

  String get readableText {
    switch (type) {
      case ConditionType.maCompare:
        final left = params['left_period'];
        final right = params['right_period'];
        final operator = switch (params['operator']) {
          '>' => '위에 있음',
          '<' => '아래에 있음',
          '>=' => '이상',
          '<=' => '이하',
          'cross_above' => '상향 돌파',
          'cross_below' => '하향 돌파',
          _ => '비교',
        };
        return 'MA$left가 MA$right $operator';
      case ConditionType.maCross:
        final long = params['long_window'] ??
            ((params['long_windows'] as List?)?.join('·') ?? 20);
        final direction = params['direction'] == 'down' ? '하향' : '상향';
        return '5일선이 $long일선을 오늘 $direction 돌파';
      case ConditionType.volumeRatio:
        return '거래량이 20일 평균의 ${params['value']}배 이상';
      case ConditionType.marketCap:
        final value = (params['value'] as num? ?? 0) / 100000000;
        return '시가총액 ${value.toStringAsFixed(0)}억원 이상';
      case ConditionType.closeVsMa:
        return '현재가가 ${params['window']}일선 ${params['side'] == 'below' ? '아래' : '위'}';
      case ConditionType.price:
        return '현재가 ${params['operator']} ${params['value']}';
      case ConditionType.changePct:
        return '전일 대비 등락률 ${params['operator']} ${params['value']}%';
      case ConditionType.rsiRange:
        return 'RSI ${params['min']}~${params['max']}';
      case ConditionType.tradingValue:
        return '거래대금 ${params['value']} 이상';
      case ConditionType.isHalted:
        return '거래정지 종목 제외';
      case ConditionType.pullback:
        return '상승 추세의 이동평균선 부근 눌림목';
      case ConditionType.boxBreakout:
        return '최근 박스 상단을 거래량과 함께 돌파';
      case ConditionType.periodBreakout:
        return '최근 고점을 종가로 돌파';
      case ConditionType.oversoldRebound:
        return 'RSI 과매도 구간에서 재상승';
      case ConditionType.maAlignmentStart:
        return '최근 5일 안에 이동평균 정배열 시작';
      case ConditionType.volatilitySqueezeBreakout:
        return '변동성 수축 뒤 상단 돌파';
      case ConditionType.longBottomBreakout:
        return '장기 바닥권에서 120일선 회복';
      case ConditionType.volumePullback:
        return '거래량이 감소한 상승 추세 눌림';
      case ConditionType.gapHold:
        return '갭 상승 뒤 시가 부근 유지';
      default:
        return _genericReadableText(type, params);
    }
  }

  @override
  List<Object?> get props => [type, params];
}

class ScreenerRequest extends Equatable {
  const ScreenerRequest({
    required this.markets,
    required this.conditions,
    this.page = 1,
    this.pageSize = 30,
    this.sortField = 'volume_ratio_20',
    this.sortDirection = 'desc',
    this.logic = 'AND',
  });

  final List<String> markets;
  final List<ScreenerCondition> conditions;
  final int page;
  final int pageSize;
  final String sortField;
  final String sortDirection;
  final String logic;

  Map<String, dynamic> toJson() => {
        'markets': markets,
        'logic': logic,
        'conditions': conditions.map((item) => item.toJson()).toList(),
        'groups': <dynamic>[],
        'sort': {'field': sortField, 'direction': sortDirection},
        'page': page,
        'page_size': pageSize,
      };

  @override
  List<Object?> get props => [
        markets,
        conditions,
        page,
        pageSize,
        sortField,
        sortDirection,
        logic,
      ];
}

String _genericReadableText(String type, Map<String, dynamic> params) {
  final labels = <String, String>{
    ConditionType.maAlignment: '이동평균 정렬',
    ConditionType.maDistance: '이동평균 이격도',
    ConditionType.maSlope: '이동평균 기울기',
    ConditionType.returnNDays: '기간 수익률',
    ConditionType.volume: '거래량',
    ConditionType.volumeSurge: '거래량 급증',
    ConditionType.macd: 'MACD',
    ConditionType.macdCross: 'MACD 교차',
    ConditionType.bollingerPosition: '볼린저밴드 위치',
    ConditionType.candlePattern: '캔들 패턴',
    ConditionType.technicalMetric: '기술지표',
    ConditionType.trend: '추세',
    ConditionType.name: '종목명',
    ConditionType.symbol: '종목 코드',
    ConditionType.exchange: '거래소',
    ConditionType.instrumentType: '종목 유형',
    ConditionType.market: '시장',
    ConditionType.isPreferred: '우선주 제외',
  };
  final label = labels[type] ?? type;
  final visible = params.entries
      .where((entry) => !{'metric', 'field', 'emit_signal'}.contains(entry.key))
      .map((entry) => '${entry.key} ${entry.value}')
      .join(' · ');
  return visible.isEmpty ? label : '$label · $visible';
}

class CrossSignal extends Equatable {
  const CrossSignal({
    this.type = 'ma_cross',
    this.label = '',
    this.signalDate,
    this.shortWindow,
    this.longWindow,
    this.direction,
    this.currentShortValue,
    this.currentLongValue,
    this.distancePct,
    this.volumeRatio20,
    this.isConfirmed = true,
  });

  factory CrossSignal.fromJson(Map<String, dynamic> json) => CrossSignal(
        type: json['type'] as String? ?? 'ma_cross',
        label: json['label'] as String? ?? '',
        signalDate: json['signal_date'] == null
            ? null
            : DateTime.parse(json['signal_date'] as String),
        shortWindow: json['short_window'] as int?,
        longWindow: json['long_window'] as int?,
        direction: json['direction'] as String?,
        currentShortValue: (json['current_short_value'] as num?)?.toDouble(),
        currentLongValue: (json['current_long_value'] as num?)?.toDouble(),
        distancePct: (json['distance_pct'] as num?)?.toDouble(),
        volumeRatio20: (json['volume_ratio_20'] as num?)?.toDouble(),
        isConfirmed: json['is_confirmed'] as bool,
      );

  final String type;
  final String label;
  final DateTime? signalDate;
  final int? shortWindow;
  final int? longWindow;
  final String? direction;
  final double? currentShortValue;
  final double? currentLongValue;
  final double? distancePct;
  final double? volumeRatio20;
  final bool isConfirmed;

  String get displayLabel => label.isNotEmpty
      ? label
      : shortWindow != null && longWindow != null
          ? '$shortWindow→$longWindow ${direction == 'down' ? '하향' : '상향'} 돌파'
          : '조건 충족';

  @override
  List<Object?> get props => [
        type,
        label,
        signalDate,
        shortWindow,
        longWindow,
        direction,
      ];
}

class SparkPoint extends Equatable {
  const SparkPoint(this.date, this.close);
  factory SparkPoint.fromJson(Map<String, dynamic> json) => SparkPoint(
        DateTime.parse(json['date'] as String),
        (json['close'] as num).toDouble(),
      );

  final DateTime date;
  final double close;

  @override
  List<Object?> get props => [date, close];
}

class ScreenerResultItem extends Equatable {
  const ScreenerResultItem({
    required this.market,
    required this.exchange,
    required this.symbol,
    required this.name,
    required this.currency,
    required this.currentPrice,
    required this.changePct,
    required this.marketCap,
    required this.volumeRatio20,
    required this.signals,
    required this.sparkline,
    this.sector,
    this.dataDate,
    this.isFinal = true,
  });

  factory ScreenerResultItem.fromJson(Map<String, dynamic> json) =>
      ScreenerResultItem(
        market: json['market'] as String,
        exchange: json['exchange'] as String? ?? json['market'] as String,
        symbol: json['symbol'] as String,
        name: json['name'] as String,
        currency: json['currency'] as String,
        sector: json['sector'] as String?,
        currentPrice: (json['current_price'] as num).toDouble(),
        changePct: (json['change_pct'] as num?)?.toDouble(),
        marketCap: (json['market_cap'] as num?)?.toDouble(),
        volumeRatio20: (json['volume_ratio_20'] as num?)?.toDouble(),
        signals: (json['signals'] as List<dynamic>? ?? const [])
            .map((item) => CrossSignal.fromJson(item as Map<String, dynamic>))
            .toList(),
        sparkline: (json['sparkline'] as List<dynamic>? ?? const [])
            .map((item) => SparkPoint.fromJson(item as Map<String, dynamic>))
            .toList(),
        dataDate: json['data_date'] == null
            ? null
            : DateTime.parse(json['data_date'] as String),
        isFinal: json['is_final'] as bool? ?? true,
      );

  final String market;
  final String exchange;
  final String symbol;
  final String name;
  final String currency;
  final String? sector;
  final double currentPrice;
  final double? changePct;
  final double? marketCap;
  final double? volumeRatio20;
  final List<CrossSignal> signals;
  final List<SparkPoint> sparkline;
  final DateTime? dataDate;
  final bool isFinal;

  String get uniqueKey => '$market|$exchange|$symbol';

  @override
  List<Object?> get props => [market, exchange, symbol, currentPrice, signals];
}

class ScreenerResult extends Equatable {
  const ScreenerResult({
    required this.items,
    required this.totalUniqueInstruments,
    required this.totalSignals,
    required this.page,
    required this.pageSize,
    required this.hasNext,
    this.appliedFilters = const {},
    this.generatedAt,
    this.universeCount = 0,
    this.scannedCount = 0,
    this.coveragePercent = 0,
    this.coverageStatus = 'complete',
  });

  factory ScreenerResult.fromJson(Map<String, dynamic> json) => ScreenerResult(
        items: (json['items'] as List<dynamic>)
            .map(
              (item) =>
                  ScreenerResultItem.fromJson(item as Map<String, dynamic>),
            )
            .toList(),
        totalUniqueInstruments:
            (json['total_unique_instruments'] ?? json['total']) as int,
        totalSignals: (json['total_signals'] as int?) ??
            (json['items'] as List<dynamic>? ?? const []).fold<int>(
              0,
              (sum, item) =>
                  sum +
                  ((item as Map)['signals'] as List<dynamic>? ?? const [])
                      .length,
            ),
        page: json['page'] as int,
        pageSize: json['page_size'] as int,
        hasNext: json['has_next'] as bool,
        appliedFilters: Map<String, dynamic>.from(
          json['applied_filters'] as Map? ?? const {},
        ),
        generatedAt: json['generated_at'] == null
            ? null
            : DateTime.parse(json['generated_at'] as String),
        universeCount: json['universe_count'] as int? ?? 0,
        scannedCount: json['scanned_count'] as int? ?? 0,
        coveragePercent: (json['coverage_percent'] as num? ?? 0).toDouble(),
        coverageStatus: json['coverage_status'] as String? ?? 'complete',
      );

  final List<ScreenerResultItem> items;
  final int totalUniqueInstruments;
  final int totalSignals;
  final int page;
  final int pageSize;
  final bool hasNext;
  final Map<String, dynamic> appliedFilters;
  final DateTime? generatedAt;
  final int universeCount;
  final int scannedCount;
  final double coveragePercent;
  final String coverageStatus;

  ScreenerResult append(ScreenerResult next) {
    final merged = <String, ScreenerResultItem>{
      for (final item in items) item.uniqueKey: item,
      for (final item in next.items) item.uniqueKey: item,
    };
    return ScreenerResult(
      items: merged.values.toList(),
      totalUniqueInstruments: next.totalUniqueInstruments,
      totalSignals: next.totalSignals,
      page: next.page,
      pageSize: next.pageSize,
      hasNext: next.hasNext,
      appliedFilters: next.appliedFilters,
      generatedAt: next.generatedAt,
      universeCount: next.universeCount,
      scannedCount: next.scannedCount,
      coveragePercent: next.coveragePercent,
      coverageStatus: next.coverageStatus,
    );
  }

  @override
  List<Object?> get props => [
        items,
        totalUniqueInstruments,
        totalSignals,
        page,
        hasNext,
      ];
}

class ScreenerPreset extends Equatable {
  const ScreenerPreset({
    required this.key,
    required this.name,
    required this.description,
    required this.category,
    required this.isCore,
    required this.supported,
    required this.conditionLines,
    required this.conditions,
    this.unavailableReason,
  });

  factory ScreenerPreset.fromJson(Map<String, dynamic> json) {
    final group = Map<String, dynamic>.from(json['conditions'] as Map);
    return ScreenerPreset(
      key: json['key'] as String,
      name: json['name'] as String,
      description: json['description'] as String,
      category: json['category'] as String,
      isCore: json['is_core'] as bool? ?? false,
      supported: json['supported'] as bool? ?? true,
      unavailableReason: json['unavailable_reason'] as String?,
      conditionLines: List<String>.from(
        json['condition_lines'] as List? ?? const [],
      ),
      conditions: (group['conditions'] as List<dynamic>? ?? const [])
          .map(
            (value) => ScreenerCondition.fromJson(
              Map<String, dynamic>.from(value as Map),
            ),
          )
          .toList(),
    );
  }

  final String key;
  final String name;
  final String description;
  final String category;
  final bool isCore;
  final bool supported;
  final String? unavailableReason;
  final List<String> conditionLines;
  final List<ScreenerCondition> conditions;

  @override
  List<Object?> get props => [key, supported, conditions];
}

class ConditionParameterOption extends Equatable {
  const ConditionParameterOption({required this.value, required this.label});

  factory ConditionParameterOption.fromJson(Map<String, dynamic> json) =>
      ConditionParameterOption(
          value: json['value'], label: json['label'] as String);

  final dynamic value;
  final String label;

  @override
  List<Object?> get props => [value, label];
}

class ConditionParameterField extends Equatable {
  const ConditionParameterField({
    required this.key,
    required this.label,
    required this.type,
    required this.options,
    this.required = false,
  });

  factory ConditionParameterField.fromJson(Map<String, dynamic> json) =>
      ConditionParameterField(
        key: json['key'] as String,
        label: json['label'] as String,
        type: json['type'] as String,
        required: json['required'] as bool? ?? false,
        options: (json['options'] as List<dynamic>? ?? const [])
            .map(
              (value) => ConditionParameterOption.fromJson(
                Map<String, dynamic>.from(value as Map),
              ),
            )
            .toList(),
      );

  final String key;
  final String label;
  final String type;
  final bool required;
  final List<ConditionParameterOption> options;

  @override
  List<Object?> get props => [key, label, type, required, options];
}

class ConditionCatalogItem extends Equatable {
  const ConditionCatalogItem({
    required this.id,
    required this.category,
    required this.label,
    required this.description,
    required this.type,
    required this.supported,
    required this.defaultParams,
    required this.fields,
    required this.editorType,
    required this.backtestSupported,
    this.reason,
  });

  factory ConditionCatalogItem.fromJson(Map<String, dynamic> json) {
    final schema = Map<String, dynamic>.from(
      json['parameter_schema'] as Map? ?? const {},
    );
    return ConditionCatalogItem(
      id: json['id'] as String,
      category: json['category'] as String,
      label: json['label'] as String,
      description: json['description'] as String? ?? '',
      type: json['type'] as String?,
      supported: json['supported'] as bool? ?? false,
      defaultParams: Map<String, dynamic>.from(
        json['default_params'] as Map? ?? const {},
      ),
      fields: (schema['fields'] as List<dynamic>? ?? const [])
          .map(
            (value) => ConditionParameterField.fromJson(
              Map<String, dynamic>.from(value as Map),
            ),
          )
          .toList(),
      editorType: json['editor_type'] as String? ?? 'form',
      backtestSupported: json['backtest_supported'] as bool? ?? false,
      reason: json['reason'] as String?,
    );
  }

  final String id;
  final String category;
  final String label;
  final String description;
  final String? type;
  final bool supported;
  final Map<String, dynamic> defaultParams;
  final List<ConditionParameterField> fields;
  final String editorType;
  final bool backtestSupported;
  final String? reason;

  @override
  List<Object?> get props => [id, supported, defaultParams, fields];
}
