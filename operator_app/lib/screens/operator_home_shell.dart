import 'package:flutter/material.dart';
import '../widgets/common.dart';
import 'operator_dashboard_screen.dart';
import 'bookings_management_screen.dart';
import 'listings_management_screen.dart';
import 'earnings_screen.dart';
import 'profile_screen.dart';

/// Root shell for a signed-in operator: Dashboard, Bookings, Listings,
/// Earnings, Profile. Settings/Settlements live inside Profile.
class OperatorHomeShell extends StatefulWidget {
  const OperatorHomeShell({super.key});

  @override
  State<OperatorHomeShell> createState() => _OperatorHomeShellState();
}

class _OperatorHomeShellState extends State<OperatorHomeShell> {
  int _index = 0;

  final _screens = const [
    OperatorDashboardScreen(),
    BookingsManagementScreen(),
    ListingsManagementScreen(),
    EarningsScreen(),
    ProfileScreen(),
  ];

  final _items = const [
    (icon: Icons.space_dashboard_outlined, active: Icons.space_dashboard_rounded, label: 'Dashboard'),
    (icon: Icons.event_note_outlined, active: Icons.event_note_rounded, label: 'Bookings'),
    (icon: Icons.photo_library_outlined, active: Icons.photo_library_rounded, label: 'Listings'),
    (icon: Icons.payments_outlined, active: Icons.payments_rounded, label: 'Earnings'),
    (icon: Icons.person_outline_rounded, active: Icons.person_rounded, label: 'Profile'),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(index: _index, children: _screens),
      bottomNavigationBar: PortalNavBar(index: _index, items: _items, onTap: (i) => setState(() => _index = i)),
    );
  }
}
