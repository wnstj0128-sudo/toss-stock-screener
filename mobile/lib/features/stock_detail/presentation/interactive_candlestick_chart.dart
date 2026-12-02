import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:toss_stock_screener/features/stock_detail/domain/stock_chart_models.dart';

class InteractiveCandlestickChart extends StatefulWidget {
  const InteractiveCandlestickChart({
    required this.candles,
    required this.signals,
    this.quote,
    super.key,
  });

  final List<StockCandle> candles;
  final List<ChartSignal> signals;
  final StockQuote? quote;

  @override
  State<InteractiveCandlestickChart> createState() =>
      _InteractiveCandlestickChartState();
}

class _InteractiveCandlestickChartState
    extends State<InteractiveCandlestickChart> {
  late List<StockCandle> _candles;
  final Set<int> _movingAverages = {5, 20, 60, 120};
  int _visibleCount = 60;
  int _endIndex = 0;
  int? _selectedIndex;
  int _scaleStartVisible = 60;
  int _scaleStartEnd = 0;
  Offset _scaleStartFocal = Offset.zero;

  @override
  void initState() {
    super.initState();
    _candles = _withQuote(widget.candles);
    _resetViewport();
  }

  @override
  void didUpdateWidget(covariant InteractiveCandlestickChart oldWidget) {
    super.didUpdateWidget(oldWidget);
    final baseSeriesChanged = oldWidget.candles != widget.candles;
    final wasAtLatest = _endIndex >= _candles.length - 1;
    _candles = _withQuote(widget.candles);
    if (baseSeriesChanged) {
      _resetViewport();
    } else if (wasAtLatest) {
      _endIndex = math.max(0, _candles.length - 1);
    }
    if (_selectedIndex != null && _selectedIndex! >= _candles.length) {
      _selectedIndex = null;
    }
  }

  List<StockCandle> _withQuote(List<StockCandle> candles) {
    final quote = widget.quote;
    return quote == null || quote.currentCandle == null
        ? List.of(candles)
        : mergeCurrentCandle(candles, quote.currentCandle!);
  }

  void _resetViewport() {
    _visibleCount = math.min(60, math.max(1, _candles.length));
    _endIndex = math.max(0, _candles.length - 1);
    _selectedIndex = _candles.isEmpty ? null : _candles.length - 1;
  }

  int get _startIndex => math.max(0, _endIndex - _visibleCount + 1);

  @override
  Widget build(BuildContext context) {
    if (_candles.isEmpty) {
      return const SizedBox(
        height: 430,
        child: Center(child: Text('표시할 차트 데이터가 없습니다.')),
      );
    }
    final selected = _selectedIndex == null ? null : _candles[_selectedIndex!];
    final selectedSignals = selected == null
        ? const <ChartSignal>[]
        : widget.signals
            .where((signal) => _sameDate(signal.date, selected.date))
            .toList();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final window in const [5, 20, 60, 120])
                Padding(
                  padding: const EdgeInsets.only(right: 6),
                  child: FilterChip(
                    key: ValueKey('ma-toggle-$window'),
                    selected: _movingAverages.contains(window),
                    label: Text('MA$window'),
                    onSelected: (selected) => setState(() {
                      selected
                          ? _movingAverages.add(window)
                          : _movingAverages.remove(window);
                    }),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 8),
        Semantics(
          label: '캔들스틱 주가 차트. 두 손가락으로 확대하거나 좌우로 이동할 수 있습니다.',
          child: SizedBox(
            width: double.infinity,
            height: 430,
            child: LayoutBuilder(
              builder: (context, constraints) => Listener(
                onPointerDown: (event) =>
                    _selectAt(event.localPosition.dx, constraints.maxWidth),
                child: GestureDetector(
                  key: const Key('interactive-candle-gesture'),
                  behavior: HitTestBehavior.opaque,
                  onDoubleTap: () => setState(_resetViewport),
                  onScaleStart: (details) {
                    _scaleStartVisible = _visibleCount;
                    _scaleStartEnd = _endIndex;
                    _scaleStartFocal = details.localFocalPoint;
                  },
                  onScaleUpdate: (details) {
                    final maxVisible = math.max(1, _candles.length);
                    final nextVisible = (_scaleStartVisible / details.scale)
                        .round()
                        .clamp(math.min(8, maxVisible), maxVisible)
                        .toInt();
                    final candleWidth =
                        constraints.maxWidth / math.max(1, _scaleStartVisible);
                    final shifted =
                        ((_scaleStartFocal.dx - details.localFocalPoint.dx) /
                                math.max(1, candleWidth))
                            .round();
                    setState(() {
                      _visibleCount = nextVisible;
                      _endIndex = (_scaleStartEnd + shifted).clamp(
                        _visibleCount - 1,
                        math.max(_visibleCount - 1, _candles.length - 1),
                      );
                    });
                  },
                  onTapUp: (details) =>
                      _selectAt(details.localPosition.dx, constraints.maxWidth),
                  onLongPressStart: (details) =>
                      _selectAt(details.localPosition.dx, constraints.maxWidth),
                  onLongPressMoveUpdate: (details) =>
                      _selectAt(details.localPosition.dx, constraints.maxWidth),
                  child: Stack(
                    children: [
                      SizedBox.shrink(
                        key: ValueKey(
                            'chart-viewport-$_visibleCount-$_endIndex'),
                      ),
                      Positioned.fill(
                        child: CustomPaint(
                          key: const Key('candlestick-painter'),
                          painter: _CandlestickPainter(
                            candles: _candles,
                            signals: widget.signals,
                            startIndex: _startIndex,
                            endIndex: _endIndex,
                            movingAverages: Set<int>.of(_movingAverages),
                            selectedIndex: _selectedIndex,
                            latestPrice: widget.quote?.lastPrice,
                            colorScheme: Theme.of(context).colorScheme,
                          ),
                        ),
                      ),
                      if (selected != null)
                        Positioned(
                          top: 8,
                          left: 8,
                          right: 70,
                          child: _OhlcTooltip(
                            candle: selected,
                            signals: selectedSignals,
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }

  void _selectAt(double dx, double width) {
    final count = _endIndex - _startIndex + 1;
    final chartWidth = math.max(1.0, width - 60);
    final local = (dx.clamp(0, chartWidth) / chartWidth * count).floor().clamp(
          0,
          count - 1,
        );
    setState(() => _selectedIndex = _startIndex + local);
  }
}

class _OhlcTooltip extends StatelessWidget {
  const _OhlcTooltip({required this.candle, required this.signals});
  final StockCandle candle;
  final List<ChartSignal> signals;

  @override
  Widget build(BuildContext context) => Container(
        key: const Key('ohlc-tooltip'),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: Theme.of(
            context,
          ).colorScheme.inverseSurface.withValues(alpha: 0.92),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Text(
          '${_date(candle.date)}  시 ${_price(candle.open)}  고 ${_price(candle.high)}\n'
          '저 ${_price(candle.low)}  종 ${_price(candle.close)}'
          '${signals.isEmpty ? '' : '\n${signals.map((value) => value.label).join(' · ')}'}',
          style: TextStyle(
            color: Theme.of(context).colorScheme.onInverseSurface,
            fontSize: 12,
          ),
        ),
      );
}

class _CandlestickPainter extends CustomPainter {
  const _CandlestickPainter({
    required this.candles,
    required this.signals,
    required this.startIndex,
    required this.endIndex,
    required this.movingAverages,
    required this.selectedIndex,
    required this.latestPrice,
    required this.colorScheme,
  });

  final List<StockCandle> candles;
  final List<ChartSignal> signals;
  final int startIndex;
  final int endIndex;
  final Set<int> movingAverages;
  final int? selectedIndex;
  final double? latestPrice;
  final ColorScheme colorScheme;

  @override
  void paint(Canvas canvas, Size size) {
    final visible = candles.sublist(startIndex, endIndex + 1);
    if (visible.isEmpty) return;
    const axisWidth = 58.0;
    const top = 12.0;
    final chartRight = size.width - axisWidth;
    final priceBottom = size.height * 0.72;
    final volumeTop = priceBottom + 28;
    final volumeBottom = size.height - 28;
    final candleHigh = visible.map((value) => value.high).reduce(math.max);
    final candleLow = visible.map((value) => value.low).reduce(math.min);
    final high =
        latestPrice == null ? candleHigh : math.max(candleHigh, latestPrice!);
    final low =
        latestPrice == null ? candleLow : math.min(candleLow, latestPrice!);
    final padding = math.max((high - low) * 0.08, high.abs() * 0.002);
    final maxPrice = high + padding;
    final minPrice = low - padding;
    final priceRange = math.max(0.0001, maxPrice - minPrice);
    final maxVolume = visible.map((value) => value.volume).reduce(math.max);
    final slot = chartRight / visible.length;
    final bodyWidth = (slot * 0.62).clamp(1.5, 12.0);
    final gridPaint = Paint()
      ..color = colorScheme.outlineVariant.withValues(alpha: 0.55)
      ..strokeWidth = 1;

    double yFor(double value) =>
        top + (maxPrice - value) / priceRange * (priceBottom - top);
    double xFor(int localIndex) => slot * (localIndex + 0.5);

    for (var line = 0; line <= 4; line++) {
      final y = top + (priceBottom - top) * line / 4;
      canvas.drawLine(Offset(0, y), Offset(chartRight, y), gridPaint);
      _drawText(
        canvas,
        _price(maxPrice - priceRange * line / 4),
        Offset(chartRight + 5, y - 7),
        colorScheme.onSurfaceVariant,
        10,
      );
    }

    for (var index = 0; index < visible.length; index++) {
      final candle = visible[index];
      final x = xFor(index);
      final rising = candle.close >= candle.open;
      final color = rising ? const Color(0xFFD64545) : const Color(0xFF2563B9);
      final paint = Paint()
        ..color = color
        ..strokeWidth = 1.2;
      canvas.drawLine(
        Offset(x, yFor(candle.high)),
        Offset(x, yFor(candle.low)),
        paint,
      );
      final bodyTop = yFor(math.max(candle.open, candle.close));
      final bodyBottom = yFor(math.min(candle.open, candle.close));
      canvas.drawRect(
        Rect.fromLTRB(
          x - bodyWidth / 2,
          bodyTop,
          x + bodyWidth / 2,
          math.max(bodyTop + 1.4, bodyBottom),
        ),
        paint,
      );
      final volumeHeight = maxVolume == 0
          ? 0
          : candle.volume / maxVolume * (volumeBottom - volumeTop);
      canvas.drawRect(
        Rect.fromLTRB(
          x - bodyWidth / 2,
          volumeBottom - volumeHeight,
          x + bodyWidth / 2,
          volumeBottom,
        ),
        Paint()..color = color.withValues(alpha: 0.45),
      );
    }

    _drawMovingAverage(canvas, visible, 5, const Color(0xFF3B82F6), xFor, yFor);
    _drawMovingAverage(
      canvas,
      visible,
      20,
      const Color(0xFFF59E0B),
      xFor,
      yFor,
    );
    _drawMovingAverage(
      canvas,
      visible,
      60,
      const Color(0xFF14B8A6),
      xFor,
      yFor,
    );
    _drawMovingAverage(
      canvas,
      visible,
      120,
      const Color(0xFF8B5CF6),
      xFor,
      yFor,
    );

    for (var index = 0; index < visible.length; index++) {
      final matching = signals.where(
        (signal) => _sameDate(signal.date, visible[index].date),
      );
      if (matching.isEmpty) continue;
      final x = xFor(index);
      final y = yFor(visible[index].high) - 8;
      final path = Path()
        ..moveTo(x, y)
        ..lineTo(x - 5, y - 8)
        ..lineTo(x + 5, y - 8)
        ..close();
      canvas.drawPath(path, Paint()..color = const Color(0xFFF59E0B));
    }

    final latestLinePrice = latestPrice ?? visible.last.close;
    final latestY = yFor(latestLinePrice);
    final latestPaint = Paint()
      ..color = colorScheme.primary
      ..strokeWidth = 1;
    for (double x = 0; x < chartRight; x += 7) {
      canvas.drawLine(
        Offset(x, latestY),
        Offset(math.min(x + 4, chartRight), latestY),
        latestPaint,
      );
    }
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromLTWH(chartRight + 2, latestY - 10, axisWidth - 4, 20),
        const Radius.circular(6),
      ),
      Paint()..color = colorScheme.primary,
    );
    _drawText(
      canvas,
      _price(latestLinePrice),
      Offset(chartRight + 6, latestY - 7),
      colorScheme.onPrimary,
      10,
    );

    if (selectedIndex != null &&
        selectedIndex! >= startIndex &&
        selectedIndex! <= endIndex) {
      final local = selectedIndex! - startIndex;
      final x = xFor(local);
      final y = yFor(candles[selectedIndex!].close);
      final crossPaint = Paint()
        ..color = colorScheme.onSurface.withValues(alpha: 0.55)
        ..strokeWidth = 1;
      canvas.drawLine(Offset(x, top), Offset(x, volumeBottom), crossPaint);
      canvas.drawLine(Offset(0, y), Offset(chartRight, y), crossPaint);
    }

    _drawText(
      canvas,
      _date(visible.first.date),
      Offset(0, size.height - 18),
      colorScheme.onSurfaceVariant,
      10,
    );
    _drawText(
      canvas,
      _date(visible.last.date),
      Offset(math.max(0, chartRight - 58), size.height - 18),
      colorScheme.onSurfaceVariant,
      10,
    );
  }

  void _drawMovingAverage(
    Canvas canvas,
    List<StockCandle> visible,
    int window,
    Color color,
    double Function(int) xFor,
    double Function(double) yFor,
  ) {
    if (!movingAverages.contains(window)) return;
    final path = Path();
    var started = false;
    for (var index = 0; index < visible.length; index++) {
      final value = switch (window) {
        5 => visible[index].ma5,
        20 => visible[index].ma20,
        60 => visible[index].ma60,
        _ => visible[index].ma120,
      };
      if (value == null) continue;
      final point = Offset(xFor(index), yFor(value));
      started
          ? path.lineTo(point.dx, point.dy)
          : path.moveTo(point.dx, point.dy);
      started = true;
    }
    canvas.drawPath(
      path,
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4,
    );
  }

  @override
  bool shouldRepaint(covariant _CandlestickPainter oldDelegate) =>
      oldDelegate.candles != candles ||
      oldDelegate.signals != signals ||
      oldDelegate.startIndex != startIndex ||
      oldDelegate.endIndex != endIndex ||
      oldDelegate.selectedIndex != selectedIndex ||
      oldDelegate.latestPrice != latestPrice ||
      oldDelegate.movingAverages != movingAverages ||
      oldDelegate.colorScheme != colorScheme;
}

void _drawText(
  Canvas canvas,
  String text,
  Offset offset,
  Color color,
  double size,
) {
  final painter = TextPainter(
    text: TextSpan(
      text: text,
      style: TextStyle(color: color, fontSize: size),
    ),
    textDirection: TextDirection.ltr,
  )..layout();
  painter.paint(canvas, offset);
}

bool _sameDate(DateTime left, DateTime right) =>
    left.year == right.year &&
    left.month == right.month &&
    left.day == right.day;

String _date(DateTime value) =>
    '${value.month.toString().padLeft(2, '0')}.${value.day.toString().padLeft(2, '0')}';

String _price(double value) {
  if (value.abs() >= 1000) return value.toStringAsFixed(0);
  return value.toStringAsFixed(2);
}
