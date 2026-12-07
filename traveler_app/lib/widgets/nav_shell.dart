import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../screens/explore_screen.dart';
import '../screens/upcoming_trips_screen.dart';
import '../screens/record_experience_screen.dart';
import '../screens/notifications_screen.dart';

/// Root shell for the traveler app. No account tab, no sign-in anywhere —
/// the app opens directly here. Four tabs: Explore, Trips, Review, Alerts.
class NavShell extends StatefulWidget {
  const NavShell({super.key});

  @override
  State<NavShell> createState() => _NavShellState();
}

class _NavShellState extends State<NavShell> {
  int _index = 0;

  final _screens = const [
    ExploreScreen(),
    UpcomingTripsScreen(),
    RecordExperienceScreen(),
    NotificationsScreen(),
  ];

  final _items = const [
    (icon: Icons.explore_outlined, activeIcon: Icons.explore_rounded, label: 'Explore'),
    (icon: Icons.confirmation_num_outlined, activeIcon: Icons.confirmation_num_rounded, label: 'Trips'),
    (icon: Icons.rate_review_outlined, activeIcon: Icons.rate_review_rounded, label: 'Review'),
    (icon: Icons.notifications_none_rounded, activeIcon: Icons.notifications_rounded, label: 'Alerts'),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(index: _index, children: _screens),
      bottomNavigationBar: DecoratedBox(
        // The website's mobile bottom bar: white, hairline on top, green when active.
        decoration: const BoxDecoration(
          color: Color(0xF7FFFFFF),
          border: Border(top: BorderSide(color: AppColors.granite100)),
        ),
        child: SafeArea(
          top: false,
          child: Row(
            children: List.generate(_items.length, (i) {
              final active = i == _index;
              final item = _items[i];
              final color = active ? AppColors.msasa : AppColors.granite700;
              return Expanded(
                child: Semantics(
                  selected: active,
                  button: true,
                  label: item.label,
                  excludeSemantics: true,
                  child: InkWell(
                    onTap: () => setState(() => _index = i),
                    child: Padding(
                      padding: const EdgeInsets.only(top: 9, bottom: 8),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(active ? item.activeIcon : item.icon, color: color, size: 23),
                          const SizedBox(height: 2),
                          Text(item.label,
                              style: TextStyle(
                                color: color,
                                fontSize: 11.5,
                                fontWeight: FontWeight.w700,
                                fontFamily: AppFonts.body,
                              )),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            }),
          ),
        ),
      ),
    );
  }
}
