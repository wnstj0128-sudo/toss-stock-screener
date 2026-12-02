import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:toss_stock_screener/features/home/presentation/home_screen.dart';
import 'package:toss_stock_screener/features/saved_screeners/presentation/saved_screeners_screen.dart';
import 'package:toss_stock_screener/features/screener/domain/screener_models.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_results_screen.dart';
import 'package:toss_stock_screener/features/screener/presentation/screener_screen.dart';
import 'package:toss_stock_screener/features/settings/presentation/settings_screen.dart';
import 'package:toss_stock_screener/features/stock_detail/presentation/stock_detail_screen.dart';
import 'package:toss_stock_screener/features/watchlist/presentation/watchlist_screen.dart';

final appRouter = GoRouter(
  initialLocation: '/home',
  routes: [
    ShellRoute(
      builder: (context, state, child) =>
          _MainScaffold(location: state.uri.path, child: child),
      routes: [
        GoRoute(path: '/home', builder: (context, state) => const HomeScreen()),
        GoRoute(
          path: '/screener',
          builder: (context, state) => const ScreenerScreen(),
          routes: [
            GoRoute(
              path: 'results',
              builder: (context, state) => const ScreenerResultsScreen(),
            ),
          ],
        ),
        GoRoute(
          path: '/saved',
          builder: (context, state) => const SavedScreenersScreen(),
        ),
        GoRoute(
          path: '/watchlist',
          builder: (context, state) => const WatchlistScreen(),
        ),
        GoRoute(
          path: '/settings',
          builder: (context, state) => const SettingsScreen(),
        ),
        GoRoute(
          path: '/stocks/:market/:symbol',
          builder: (context, state) => StockDetailScreen(
            market: state.pathParameters['market']!,
            symbol: state.pathParameters['symbol']!,
            searchSignals: state.extra is List<CrossSignal>
                ? state.extra! as List<CrossSignal>
                : const [],
          ),
        ),
      ],
    ),
  ],
);

class _MainScaffold extends StatelessWidget {
  const _MainScaffold({required this.location, required this.child});
  final String location;
  final Widget child;

  int get selectedIndex {
    if (location.startsWith('/screener')) return 1;
    if (location.startsWith('/saved')) return 1;
    if (location.startsWith('/watchlist')) return 2;
    if (location.startsWith('/settings')) return 3;
    return 0;
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        body: child,
        bottomNavigationBar: NavigationBar(
          selectedIndex: selectedIndex,
          onDestinationSelected: (index) => context.go(
            ['/home', '/screener', '/watchlist', '/settings'][index],
          ),
          destinations: const [
            NavigationDestination(
              icon: Icon(Icons.home_outlined),
              selectedIcon: Icon(Icons.home),
              label: '홈',
            ),
            NavigationDestination(icon: Icon(Icons.tune), label: '조건검색'),
            NavigationDestination(
                icon: Icon(Icons.star_outline), label: '관심종목'),
            NavigationDestination(
                icon: Icon(Icons.settings_outlined), label: '설정'),
          ],
        ),
      );
}
