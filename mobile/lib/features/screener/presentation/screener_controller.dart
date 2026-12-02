import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:toss_stock_screener/features/screener/data/screener_repository.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/core/settings/app_preferences.dart';

class ScreenerBuilderState {
  const ScreenerBuilderState({
    this.markets = const ['KR'],
    this.conditions = const [],
    this.result,
    this.error,
    this.isLoading = false,
    this.isLoadingMore = false,
    this.selectedPreset,
    this.logic = 'AND',
  });

  final List<String> markets;
  final List<ScreenerCondition> conditions;
  final ScreenerResult? result;
  final Object? error;
  final bool isLoading;
  final bool isLoadingMore;
  final ScreenerPreset? selectedPreset;
  final String logic;

  ScreenerBuilderState copyWith({
    List<String>? markets,
    List<ScreenerCondition>? conditions,
    ScreenerResult? result,
    Object? error,
    bool? isLoading,
    bool? isLoadingMore,
    ScreenerPreset? selectedPreset,
    bool clearResult = false,
    bool clearPreset = false,
    String? logic,
  }) =>
      ScreenerBuilderState(
        markets: markets ?? this.markets,
        conditions: conditions ?? this.conditions,
        result: clearResult ? null : (result ?? this.result),
        error: error,
        isLoading: isLoading ?? this.isLoading,
        isLoadingMore: isLoadingMore ?? this.isLoadingMore,
        selectedPreset:
            clearPreset ? null : (selectedPreset ?? this.selectedPreset),
        logic: logic ?? this.logic,
      );
}

class ScreenerController extends StateNotifier<ScreenerBuilderState> {
  ScreenerController(this.repository, {String initialMarket = 'KR'})
      : _initialMarket = initialMarket,
        super(ScreenerBuilderState(markets: [initialMarket]));
  final ScreenerRepositoryBase repository;
  final String _initialMarket;
  CancelToken? _cancelToken;
  int _requestGeneration = 0;

  void setMarkets(List<String> markets) =>
      state = state.copyWith(markets: markets, clearResult: true);

  void setLogic(String logic) => state = state.copyWith(
        logic: logic,
        clearResult: true,
        clearPreset: true,
      );

  void addCondition(ScreenerCondition condition) => state = state.copyWith(
        conditions: [...state.conditions, condition],
        clearResult: true,
        clearPreset: true,
      );

  void removeCondition(int index) {
    final copy = [...state.conditions]..removeAt(index);
    state = state.copyWith(
      conditions: copy,
      clearResult: true,
      clearPreset: true,
    );
  }

  void reset() {
    _cancelToken?.cancel();
    state = ScreenerBuilderState(markets: [_initialMarket]);
  }

  void applyTemplate(List<ScreenerCondition> conditions) => state = state
      .copyWith(conditions: conditions, clearResult: true, clearPreset: true);

  void applyPreset(ScreenerPreset preset) => state = state.copyWith(
        conditions: preset.conditions,
        selectedPreset: preset,
        logic: 'AND',
        clearResult: true,
      );

  void loadResult({
    required List<String> markets,
    required ScreenerResult result,
  }) {
    state = ScreenerBuilderState(markets: markets, result: result);
  }

  Future<void> run() async {
    if (state.conditions.isEmpty) {
      state = state.copyWith(
        error: StateError('검색 조건은 하나 이상이어야 합니다.'),
        clearResult: true,
      );
      return;
    }
    _cancelToken?.cancel();
    _cancelToken = CancelToken();
    final generation = ++_requestGeneration;
    final markets = List<String>.from(state.markets);
    final conditions = List<ScreenerCondition>.from(state.conditions);
    state = state.copyWith(isLoading: true, error: null, clearResult: true);
    try {
      final result = await repository.run(
        ScreenerRequest(
          markets: markets,
          conditions: conditions,
          logic: state.logic,
        ),
        cancelToken: _cancelToken,
      );
      if (generation == _requestGeneration) {
        state = state.copyWith(result: result, isLoading: false);
      }
    } on DioException catch (error) {
      if (!CancelToken.isCancel(error)) {
        state = state.copyWith(
          error: error,
          isLoading: false,
          clearResult: true,
        );
      }
    } catch (error) {
      state = state.copyWith(error: error, isLoading: false, clearResult: true);
    }
  }

  Future<void> loadNextPage() async {
    final current = state.result;
    if (current == null || !current.hasNext || state.isLoadingMore) return;
    state = state.copyWith(isLoadingMore: true, error: null);
    try {
      final next = await repository.run(
        ScreenerRequest(
          markets: state.markets,
          conditions: state.conditions,
          page: current.page + 1,
          pageSize: current.pageSize,
          logic: state.logic,
        ),
      );
      state = state.copyWith(
        result: current.append(next),
        isLoadingMore: false,
      );
    } catch (error) {
      state = state.copyWith(error: error, isLoadingMore: false);
    }
  }
}

final screenerControllerProvider =
    StateNotifierProvider<ScreenerController, ScreenerBuilderState>(
  (ref) => ScreenerController(
    ref.watch(screenerRepositoryProvider),
    initialMarket: ref.watch(defaultMarketProvider),
  ),
);
