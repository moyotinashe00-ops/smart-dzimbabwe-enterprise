import 'package:flutter/material.dart';
import '../widgets/common.dart';
import 'admin_overview_screen.dart';
import 'bookings_management_screen.dart';
import 'listings_management_screen.dart';
import 'settlements_screen.dart';
import 'profile_screen.dart';

/// Root shell for a signed-in platform admin: Overview, Bookings (all
/// operators), Listings (all operators), Settlements, Profile.
class AdminHomeShell extends StatefulWidget {
  const AdminHomeShell({super.key});

  @override
  State<AdminHomeShell> createState() => _AdminHomeShellState();
}

class _AdminHomeShellState extends State<AdminHomeShell> {
  int _index = 0;

  final _screens = const [
    AdminOverviewScreen(),
    BookingsManagementScreen(isAdmin: true),
    ListingsManagementScreen(isAdmin: true),
    SettlementsScreen(),
    ProfileScreen(isAdmin: true),
  ];

  final _items = const [
    (icon: Icons.dashboard_outlined, active: Icons.dashboard_rounded, label: 'Overview'),
    (icon: Icons.event_note_outlined, active: Icons.event_note_rounded, label: 'Bookings'),
    (icon: Icons.photo_library_outlined, active: Icons.photo_library_rounded, label: 'Listings'),
    (icon: Icons.account_balance_wallet_outlined, active: Icons.account_balance_wallet_rounded, label: 'Settlements'),
    (icon: Icons.admin_panel_settings_outlined, active: Icons.admin_panel_settings_rounded, label: 'Admin'),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(index: _index, children: _screens),
      bottomNavigationBar: PortalNavBar(index: _index, items: _items, onTap: (i) => setState(() => _index = i)),
    );
  }
}
