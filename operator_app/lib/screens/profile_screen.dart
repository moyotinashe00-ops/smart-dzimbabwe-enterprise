import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'settings_screen.dart';
import 'settlements_screen.dart';
import 'role_select_screen.dart';
import 'manage_operators_screen.dart';
import 'listing_approvals_screen.dart';
import 'listings_management_screen.dart';

class ProfileScreen extends StatefulWidget {
  final bool isAdmin;
  const ProfileScreen({super.key, this.isAdmin = false});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  HostSummary? _host;

  @override
  void initState() {
    super.initState();
    if (!widget.isAdmin) _load();
  }

  Future<void> _load() async {
    try {
      final h = await ApiService.getHostSummary();
      if (mounted) setState(() => _host = h);
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  static const _wallets = {'ecocash': 'EcoCash', 'onemoney': 'OneMoney', 'innbucks': 'InnBucks'};

  void _editBusinessDialog() {
    final h = _host;
    if (h == null) return;
    final name = TextEditingController(text: h.name);
    final phone = TextEditingController(text: h.phone);
    final payout = TextEditingController(text: h.payoutNumber);
    var wallet = _wallets.containsKey(h.payoutMethod) ? h.payoutMethod : 'ecocash';
    Map<String, String> errors = {};
    bool saving = false;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: Text('Edit business details', style: Theme.of(ctx).textTheme.headlineSmall),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: name, decoration: InputDecoration(labelText: 'Business or host name', errorText: errors['fullName'])),
                const SizedBox(height: 12),
                TextField(
                  controller: phone,
                  keyboardType: TextInputType.phone,
                  decoration: InputDecoration(labelText: 'Phone', errorText: errors['phone']),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: wallet,
                  decoration: const InputDecoration(labelText: 'Payout wallet'),
                  items: _wallets.entries.map((e) => DropdownMenuItem(value: e.key, child: Text(e.value))).toList(),
                  onChanged: (v) => wallet = v ?? wallet,
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: payout,
                  keyboardType: TextInputType.phone,
                  decoration: InputDecoration(labelText: 'Wallet number', errorText: errors['payoutNumber']),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            TextButton(
              onPressed: saving
                  ? null
                  : () async {
                      setLocal(() => saving = true);
                      final messenger = ScaffoldMessenger.of(context);
                      try {
                        final updated = await ApiService.updateHostProfile({
                          'fullName': name.text.trim(),
                          'phone': phone.text.trim(),
                          'payoutMethod': wallet,
                          'payoutNumber': payout.text.trim(),
                        });
                        if (!ctx.mounted) return;
                        Navigator.pop(ctx);
                        if (mounted) setState(() => _host = updated);
                        messenger.showSnackBar(const SnackBar(content: Text('Details saved.')));
                      } on ApiException catch (e) {
                        setLocal(() {
                          saving = false;
                          errors = e.fields;
                        });
                      }
                    },
              child: Text(saving ? 'Saving…' : 'Save'),
            ),
          ],
        ),
      ),
    );
  }

  void _helpSupportDialog() {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.card,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        title: Text('Help & support', style: Theme.of(context).textTheme.headlineSmall),
        content: Text('Smart Dzimbabwe Partner Support\n\nEmail: support@smartdzimbabwe.co.zw\nPhone: +263 242 700 000\n\nAvailable Monday to Friday, 8am – 5pm CAT.',
            style: Theme.of(context).textTheme.bodyMedium),
        actions: [
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.ink, foregroundColor: AppColors.textOnDark),
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close', style: TextStyle(fontFamily: 'HankenGrotesk', fontWeight: FontWeight.w700)),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.cream,
      body: ListView(
        padding: EdgeInsets.zero,
        children: [
          Container(
            decoration: const FriezeDecoration(),
            padding: const EdgeInsets.fromLTRB(20, 56, 20, 28),
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(widget.isAdmin ? 'Admin profile' : 'Business profile', style: Theme.of(context).textTheme.headlineSmall?.copyWith(color: AppColors.textOnDark)),
                    if (widget.isAdmin || (_host?.verified ?? false))
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(color: AppColors.gold.withValues(alpha: 0.18), borderRadius: BorderRadius.circular(20)),
                        child: Text(widget.isAdmin ? 'Staff' : 'Verified',
                            style: const TextStyle(color: AppColors.gold, fontFamily: 'HankenGrotesk', fontWeight: FontWeight.w700, fontSize: 11)),
                      ),
                  ],
                ),
                const SizedBox(height: 18),
                CircleAvatar(
                  radius: 36,
                  backgroundColor: AppColors.inkPanel,
                  child: Icon(widget.isAdmin ? Icons.admin_panel_settings_rounded : Icons.storefront_rounded, color: AppColors.gold, size: 32),
                ),
                const SizedBox(height: 12),
                Text(widget.isAdmin ? (ApiService.userName ?? 'Administrator') : (_host?.name ?? ApiService.userName ?? ''),
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(color: AppColors.textOnDark)),
                Text(
                  widget.isAdmin
                      ? 'Platform administrator'
                      : _host == null
                          ? 'Host'
                          : '${_host!.location}${_host!.payoutNumber.isEmpty ? '' : ' · paid to ${_wallets[_host!.payoutMethod] ?? 'wallet'} ••${_host!.payoutNumber.length > 3 ? _host!.payoutNumber.substring(_host!.payoutNumber.length - 3) : ''}'}',
                  style: AppTheme.onDarkTextTheme.bodySmall,
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 110),
            child: Column(
              children: [
                if (!widget.isAdmin) ...[
                  _tile(context, icon: Icons.edit_outlined, title: 'Edit business details', onTap: _editBusinessDialog),
                  _tile(context, icon: Icons.photo_library_outlined, title: 'My listings', onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ListingsManagementScreen(isAdmin: false)))),
                  _tile(context, icon: Icons.account_balance_wallet_outlined, title: 'Settlements', onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const SettlementsScreen()))),
                ] else ...[
                  _tile(context, icon: Icons.groups_outlined, title: 'Manage operators', onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ManageOperatorsScreen()))),
                  _tile(context, icon: Icons.rule_folder_outlined, title: 'Listing approvals', onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ListingApprovalsScreen()))),
                ],
                _tile(context, icon: Icons.settings_outlined, title: 'Settings', onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const SettingsScreen()))),
                _tile(context, icon: Icons.help_outline_rounded, title: 'Help & support', onTap: _helpSupportDialog),
                const SizedBox(height: 8),
                _tile(
                  context,
                  icon: Icons.logout_rounded,
                  title: 'Sign out',
                  danger: true,
                  onTap: () async {
                    final nav = Navigator.of(context);
                    await ApiService.logout();
                    nav.pushAndRemoveUntil(
                      MaterialPageRoute(builder: (_) => const RoleSelectScreen()),
                      (route) => false,
                    );
                  },
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _tile(BuildContext context, {required IconData icon, required String title, required VoidCallback onTap, bool danger = false}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: SmartCard(
        onTap: onTap,
        child: Row(
          children: [
            Icon(icon, size: 20, color: danger ? AppColors.danger : AppColors.textOnLight),
            const SizedBox(width: 14),
            Expanded(
              child: Text(title,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(color: danger ? AppColors.danger : AppColors.textOnLight)),
            ),
            if (!danger) const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.textOnLightMuted),
          ],
        ),
      ),
    );
  }
}
