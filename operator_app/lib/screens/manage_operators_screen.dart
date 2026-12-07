import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';

class ManageOperatorsScreen extends StatefulWidget {
  const ManageOperatorsScreen({super.key});

  @override
  State<ManageOperatorsScreen> createState() => _ManageOperatorsScreenState();
}

class _ManageOperatorsScreenState extends State<ManageOperatorsScreen> {
  List<PlatformOperator> _operators = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _fetchOperators();
  }

  Future<void> _fetchOperators() async {
    setState(() => _loading = true);
    try {
      final data = await ApiService.getOperators();
      if (mounted) setState(() => _operators = data);
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _togglePause(PlatformOperator op) async {
    final newStatus = !op.isPaused;
    if (newStatus) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('Pause ${op.businessName}?'),
          content: const Text('Their listings are hidden from guests and they are signed out until you resume them.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Pause')),
          ],
        ),
      );
      if (ok != true) return;
    }
    try {
      await ApiService.togglePauseOperator(op.id, newStatus);
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      return;
    }
    setState(() {
      op.isPaused = newStatus;
    });
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(op.isPaused ? 'Paused ${op.businessName}' : 'Resumed ${op.businessName}', style: const TextStyle(fontFamily: 'HankenGrotesk')),
          backgroundColor: AppColors.ink,
          duration: const Duration(seconds: 2),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.cream,
      appBar: AppBar(
        backgroundColor: AppColors.ink,
        foregroundColor: AppColors.textOnDark,
        title: const Text('Manage operators', style: TextStyle(fontFamily: 'YoungSerif', fontWeight: FontWeight.w400)),
        elevation: 0,
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppColors.gold))
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 100),
              children: [
                Text('${_operators.length} hosts on the platform. New hosts sign up in this app or on the website.',
                    style: Theme.of(context).textTheme.bodyMedium),
                const SizedBox(height: 16),
                if (_operators.isEmpty)
                  Center(
                    child: Padding(
                      padding: const EdgeInsets.all(40),
                      child: Text('No hosts yet.', style: Theme.of(context).textTheme.bodyMedium),
                    ),
                  ),
                ..._operators.map((op) => Padding(
                      padding: const EdgeInsets.only(bottom: 14),
                      child: SmartCard(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Expanded(
                                  child: Text(op.businessName, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleLarge),
                                ),
                                StatusPill(
                                  label: op.isPaused ? 'Paused' : 'Active',
                                  bg: op.isPaused ? AppColors.gold.withValues(alpha: 0.18) : AppColors.success.withValues(alpha: 0.15),
                                  fg: op.isPaused ? AppColors.goldDeep : AppColors.success,
                                ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text('Owner: ${op.ownerName} · ${op.email}', style: Theme.of(context).textTheme.bodySmall),
                            const SizedBox(height: 6),
                            Text('${op.listingsCount} listing${op.listingsCount == 1 ? '' : 's'}', style: const TextStyle(color: AppColors.textOnLightMuted, fontSize: 12, fontFamily: 'HankenGrotesk')),
                            const Padding(padding: EdgeInsets.symmetric(vertical: 10), child: Divider(height: 1)),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.end,
                              children: [
                                OutlinedButton.icon(
                                  onPressed: () => _togglePause(op),
                                  icon: Icon(op.isPaused ? Icons.play_arrow_rounded : Icons.pause_rounded, size: 16),
                                  label: Text(op.isPaused ? 'Resume' : 'Pause', style: const TextStyle(fontFamily: 'HankenGrotesk', fontSize: 12, fontWeight: FontWeight.w700)),
                                  style: OutlinedButton.styleFrom(
                                    foregroundColor: op.isPaused ? AppColors.success : AppColors.goldDeep,
                                    side: BorderSide(color: op.isPaused ? AppColors.success : AppColors.gold),
                                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    )),
              ],
            ),
    );
  }
}
