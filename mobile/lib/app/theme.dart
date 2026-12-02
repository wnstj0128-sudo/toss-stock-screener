import 'package:flutter/material.dart';

ThemeData buildTheme(Brightness brightness) {
  final generated = ColorScheme.fromSeed(
    seedColor: const Color(0xFF3182F6),
    brightness: brightness,
  );
  final isLight = brightness == Brightness.light;
  final scheme = generated.copyWith(
    surface: isLight ? const Color(0xFFF8FAFD) : const Color(0xFF111722),
    surfaceContainerLowest:
        isLight ? const Color(0xFFFFFFFF) : const Color(0xFF0C111A),
    surfaceContainerLow:
        isLight ? const Color(0xFFF1F5FA) : const Color(0xFF182130),
    surfaceContainer:
        isLight ? const Color(0xFFEAF0F7) : const Color(0xFF202B3A),
    outlineVariant: isLight ? const Color(0xFFDCE4EE) : const Color(0xFF344153),
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor:
        isLight ? const Color(0xFFF3F6FA) : const Color(0xFF0B1018),
    textTheme: ThemeData(brightness: brightness)
        .textTheme
        .apply(
          bodyColor:
              isLight ? const Color(0xFF172033) : const Color(0xFFEAF0F8),
          displayColor:
              isLight ? const Color(0xFF172033) : const Color(0xFFEAF0F8),
        )
        .copyWith(
          headlineMedium: ThemeData(brightness: brightness)
              .textTheme
              .headlineMedium
              ?.copyWith(
            fontWeight: FontWeight.w700,
            fontFeatures: const [FontFeature.tabularFigures()],
          ),
          titleLarge: ThemeData(
            brightness: brightness,
          ).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700),
        ),
    appBarTheme: AppBarTheme(
      elevation: 0,
      scrolledUnderElevation: 0,
      backgroundColor: Colors.transparent,
      surfaceTintColor: Colors.transparent,
      titleTextStyle: TextStyle(
        color: scheme.onSurface,
        fontSize: 20,
        fontWeight: FontWeight.w700,
      ),
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: scheme.surfaceContainerLow,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: BorderSide(color: scheme.outlineVariant.withValues(alpha: 0.7)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: scheme.surfaceContainerLow,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 15),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide.none,
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: scheme.surfaceContainerLowest,
      surfaceTintColor: Colors.transparent,
      indicatorColor: scheme.primaryContainer,
      height: 72,
    ),
    dividerTheme: DividerThemeData(color: scheme.outlineVariant),
    chipTheme: ChipThemeData(
      backgroundColor: scheme.surfaceContainer,
      side: BorderSide.none,
      shape: const StadiumBorder(),
    ),
  );
}
