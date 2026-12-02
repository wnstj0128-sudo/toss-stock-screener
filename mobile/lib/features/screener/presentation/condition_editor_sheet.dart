import 'package:flutter/material.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';

class ConditionEditorSheet extends StatefulWidget {
  const ConditionEditorSheet({required this.catalog, super.key});

  final List<ConditionCatalogItem> catalog;

  @override
  State<ConditionEditorSheet> createState() => _ConditionEditorSheetState();
}

class _ConditionEditorSheetState extends State<ConditionEditorSheet> {
  late String category;
  late ConditionCatalogItem selected;
  late Map<String, dynamic> values;
  final Map<String, TextEditingController> _controllers = {};
  String? validationMessage;

  @override
  void initState() {
    super.initState();
    final supported = widget.catalog.where((item) => item.supported).toList();
    selected = supported.firstWhere(
      (item) => item.id == 'ma_compare',
      orElse: () => supported.first,
    );
    category = selected.category;
    _resetValues();
  }

  @override
  void dispose() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    super.dispose();
  }

  void _resetValues() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    _controllers.clear();
    values = Map<String, dynamic>.from(selected.defaultParams);
    for (final field in selected.fields.where(
      (field) => field.type == 'number' || field.type == 'text',
    )) {
      _controllers[field.key] = TextEditingController(
        text: values[field.key]?.toString() ?? '',
      );
    }
    validationMessage = null;
  }

  List<ConditionCatalogItem> get supportedCatalog =>
      widget.catalog.where((item) => item.supported).toList();

  List<String> get categories =>
      supportedCatalog.map((item) => item.category).toSet().toList()..sort();

  List<ConditionCatalogItem> get categoryItems =>
      supportedCatalog.where((item) => item.category == category).toList();

  @override
  Widget build(BuildContext context) => SafeArea(
        child: SingleChildScrollView(
          padding: EdgeInsets.fromLTRB(
            20,
            0,
            20,
            24 + MediaQuery.viewInsetsOf(context).bottom,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('조건 추가', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 6),
              Text(
                '서버에서 실제로 평가할 수 있는 조건만 표시합니다.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 18),
              DropdownButtonFormField<String>(
                key: const Key('condition-category'),
                initialValue: category,
                decoration: const InputDecoration(labelText: '분류'),
                items: [
                  for (final value in categories)
                    DropdownMenuItem(value: value, child: Text(value)),
                ],
                onChanged: (value) {
                  if (value == null) return;
                  setState(() {
                    category = value;
                    selected = categoryItems.first;
                    _resetValues();
                  });
                },
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                key: const Key('condition-type'),
                initialValue: selected.id,
                isExpanded: true,
                decoration: const InputDecoration(labelText: '조건'),
                items: [
                  for (final item in categoryItems)
                    DropdownMenuItem(
                      value: item.id,
                      child: Text(
                        item.label,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                ],
                onChanged: (id) {
                  if (id == null) return;
                  setState(() {
                    selected =
                        categoryItems.firstWhere((item) => item.id == id);
                    _resetValues();
                  });
                },
              ),
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Text(
                  selected.description,
                ),
              ),
              const SizedBox(height: 16),
              for (final field in selected.fields) ...[
                _fieldEditor(field),
                const SizedBox(height: 12),
              ],
              if (selected.id == 'ma_compare')
                Text(
                  ScreenerCondition(
                    type: selected.type!,
                    params: values,
                  ).readableText,
                  key: const Key('ma-condition-preview'),
                  style: Theme.of(context).textTheme.titleSmall,
                ),
              if (validationMessage != null) ...[
                const SizedBox(height: 10),
                Text(
                  validationMessage!,
                  key: const Key('condition-validation-error'),
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ],
              const SizedBox(height: 20),
              FilledButton(
                key: const Key('confirm-condition'),
                onPressed: _add,
                child: const Text('이 조건 추가'),
              ),
            ],
          ),
        ),
      );

  Widget _fieldEditor(ConditionParameterField field) {
    if (field.type == 'boolean') {
      return SwitchListTile.adaptive(
        key: ValueKey('condition-field-${field.key}'),
        contentPadding: EdgeInsets.zero,
        title: Text(field.label),
        value: values[field.key] as bool? ?? false,
        onChanged: (value) => setState(() => values[field.key] = value),
      );
    }
    if (field.type == 'select') {
      final current = values[field.key];
      return DropdownButtonFormField<Object>(
        key: ValueKey('condition-field-${field.key}'),
        initialValue: current,
        isExpanded: true,
        decoration: InputDecoration(labelText: field.label),
        items: [
          for (final option in field.options)
            DropdownMenuItem<Object>(
              value: option.value as Object,
              enabled: !_isSameMaOption(field.key, option.value),
              child: Text(option.label),
            ),
        ],
        onChanged: (value) {
          if (value == null) return;
          setState(() {
            values[field.key] = value;
            _repairSameMovingAverage(field.key);
            validationMessage = null;
          });
        },
      );
    }
    return TextField(
      key: ValueKey('condition-field-${field.key}'),
      controller: _controllers[field.key],
      keyboardType: field.type == 'number'
          ? const TextInputType.numberWithOptions(decimal: true, signed: true)
          : TextInputType.text,
      decoration: InputDecoration(labelText: field.label),
      onChanged: (_) => setState(() => validationMessage = null),
    );
  }

  bool _isSameMaOption(String key, dynamic option) =>
      selected.id == 'ma_compare' &&
      ((key == 'left_period' && option == values['right_period']) ||
          (key == 'right_period' && option == values['left_period']));

  void _repairSameMovingAverage(String changedKey) {
    if (selected.id != 'ma_compare' ||
        values['left_period'] != values['right_period']) {
      return;
    }
    final otherKey =
        changedKey == 'left_period' ? 'right_period' : 'left_period';
    final field = selected.fields.firstWhere((item) => item.key == otherKey);
    values[otherKey] = field.options
        .map((option) => option.value)
        .firstWhere((value) => value != values[changedKey]);
  }

  void _add() {
    final params = Map<String, dynamic>.from(values);
    for (final field in selected.fields) {
      final controller = _controllers[field.key];
      if (controller == null) continue;
      final text = controller.text.trim();
      if (field.required && text.isEmpty) {
        setState(() => validationMessage = '${field.label} 값을 입력해 주세요.');
        return;
      }
      if (field.type == 'number') {
        final parsed = double.tryParse(text);
        if (parsed == null || !parsed.isFinite) {
          setState(
              () => validationMessage = '${field.label}에 올바른 숫자를 입력해 주세요.');
          return;
        }
        params[field.key] = parsed;
      } else {
        params[field.key] = text;
      }
    }
    if (selected.id == 'ma_compare' &&
        params['left_period'] == params['right_period']) {
      setState(() => validationMessage = '서로 다른 이동평균선을 선택해 주세요.');
      return;
    }
    Navigator.pop(
      context,
      ScreenerCondition(type: selected.type!, params: params),
    );
  }
}
