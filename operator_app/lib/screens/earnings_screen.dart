import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';

/// The host's money, as the website's Earnings page shows it: what has been
/// paid out, what is on its way, and each transfer to their wallet. Payouts
/// are automatic, so there is nothing to request.
class EarningsScreen extends StatefulWidget {
  const EarningsScreen({super.key});

  @override
  State<EarningsScreen> createState() => _EarningsScreenState();
}

class _EarningsScreenState extends State<EarningsScreen> {
  HostEarnings? _earnings;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final e = await ApiService.getEarnings();
      if (mounted) setState(() => _earnings = e);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _money(double v) => '\$${v.toStringAsFixed(2)}';

  @override
  Widget build(BuildContext context) {
    final e = _earnings;
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: AppColors.mist,
      body: RefreshIndicator(
        color: AppColors.msasa,
        onRefresh: _load,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(
              child: Container(
                decoration: const FriezeDecoration(),
                padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 24, 20, 30),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Your earnings, clearly.', style: AppTheme.onDarkTextTheme.displayMedium),
                    const SizedBox(height: 18),
                    Row(children: [
                      Expanded(
                          child: StatTile(
                              value: _money(e?.paidOut ?? 0),
                              label: 'Paid out',
                              icon: Icons.account_balance_wallet_rounded,
                              accent: AppColors.gold300)),
                      const SizedBox(width: 10),
                      Expanded(child: StatTile(value: _money(e?.awaiting ?? 0), label: 'On its way', icon: Icons.hourglass_top_rounded)),
                      const SizedBox(width: 10),
                      Expanded(child: StatTile(value: _money(e?.net ?? 0), label: 'Earned in all', icon: Icons.savings_rounded)),
                    ]),
                  ],
                ),
              ),
            ),
            if (_loading && e == null)
              const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
            else
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 110),
                sliver: SliverList(
                  delegate: SliverChildListDelegate([
                    if (_error != null) ...[
                      Text(_error!, style: t.bodyMedium?.copyWith(color: AppColors.red)),
                      const SizedBox(height: 12),
                    ],
                    SmartCard(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        const Eyebrow('How you get paid'),
                        const SizedBox(height: 8),
                        Text(
                          'Your share is sent to your wallet as soon as a guest pays. There is nothing to request. '
                          'Change the wallet under Profile → Edit business details.',
                          style: t.bodyMedium,
                        ),
                        if (e != null && e.gross > 0) ...[
                          const SizedBox(height: 12),
                          SplitBar(parts: [
                            (label: 'Your share', amount: e.net, color: AppColors.msasa),
                            (label: 'Fees and community levy', amount: e.fees, color: AppColors.gold),
                          ]),
                        ],
                      ]),
                    ),
                    const SizedBox(height: 22),
                    const SectionHeading(title: 'Payouts'),
                    const SizedBox(height: 12),
                    if (e == null || e.payouts.isEmpty)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 16),
                        child: Text('Payouts appear here once guests have paid for a booking.', style: t.bodyMedium),
                      )
                    else
                      ...e.payouts.map((p) {
                        final refund = p.status.toLowerCase().contains('cancel') || p.amount < 0;
                        return Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: SmartCard(
                            child: Row(
                              children: [
                                Container(
                                  width: 38,
                                  height: 38,
                                  decoration: BoxDecoration(
                                      color: refund ? AppColors.red50 : AppColors.msasa100, shape: BoxShape.circle),
                                  child: Icon(refund ? Icons.undo_rounded : Icons.arrow_downward_rounded,
                                      size: 18, color: refund ? AppColors.red : AppColors.msasa),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(p.listingTitle.isEmpty ? 'Payout' : p.listingTitle,
                                          maxLines: 1, overflow: TextOverflow.ellipsis, style: t.titleMedium),
                                      Text('${p.status} · ${DateFormat('d MMM yyyy').format(p.date)}', style: t.bodySmall),
                                    ],
                                  ),
                                ),
                                Text(_money(p.amount),
                                    style: const TextStyle(
                                        fontFamily: AppFonts.mono, fontWeight: FontWeight.w500, color: AppColors.night)),
                              ],
                            ),
                          ),
                        );
                      }),
                  ]),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
