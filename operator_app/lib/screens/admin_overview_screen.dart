import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'listing_approvals_screen.dart';

class AdminOverviewScreen extends StatefulWidget {
  const AdminOverviewScreen({super.key});

  @override
  State<AdminOverviewScreen> createState() => _AdminOverviewScreenState();
}

class _AdminOverviewScreenState extends State<AdminOverviewScreen> {
  StaffOverview? _o;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadOverviewData();
  }

  Future<void> _loadOverviewData() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final o = await ApiService.getStaffOverview();
      if (mounted) setState(() => _o = o);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  static const _crowd = {
    'quiet': (AppColors.msasa100, AppColors.msasa),
    'steady': (AppColors.falls50, AppColors.falls),
    'busy': (AppColors.gold50, AppColors.gold700),
    'saturated': (AppColors.red50, AppColors.red),
  };

  String _money(double v) => v >= 1000 ? '\$${(v / 1000).toStringAsFixed(1)}K' : '\$${v.toStringAsFixed(0)}';

  @override
  Widget build(BuildContext context) {
    final o = _o;
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: AppColors.mist,
      body: RefreshIndicator(
        color: AppColors.msasa,
        onRefresh: _loadOverviewData,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(
              child: Container(
                decoration: const FriezeDecoration(),
                padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 24, 20, 30),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Admin overview', style: AppTheme.onDarkTextTheme.displayMedium),
                    const SizedBox(height: 18),
                    Row(children: [
                      Expanded(child: StatTile(value: '${o?.hosts ?? 0}', label: 'Active hosts', icon: Icons.storefront_rounded)),
                      const SizedBox(width: 10),
                      Expanded(child: StatTile(value: '${o?.liveListings ?? 0}', label: 'Live listings', icon: Icons.photo_library_rounded)),
                    ]),
                    const SizedBox(height: 10),
                    Row(children: [
                      Expanded(
                          child: StatTile(
                              value: '${o?.listingsAwaitingApproval ?? 0}',
                              label: 'Awaiting approval',
                              icon: Icons.pending_actions_rounded)),
                      const SizedBox(width: 10),
                      Expanded(
                          child: StatTile(
                              value: _money(o?.grossThisMonth ?? 0),
                              label: 'Paid by guests, this month',
                              icon: Icons.query_stats_rounded,
                              accent: AppColors.gold300)),
                    ]),
                  ],
                ),
              ),
            ),
            if (_loading && o == null)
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
                    if (o != null) ...[
                      SmartCard(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text('This month', style: t.titleLarge),
                          const SizedBox(height: 10),
                          _row(context, 'Bookings', '${o.bookingsThisMonth}'),
                          _row(context, 'Platform fees earned', '\$${o.feesThisMonth.toStringAsFixed(2)}'),
                          _row(context, 'Hosts not yet verified', '${o.unverifiedHosts}'),
                          _row(context, 'Payouts that failed and are retrying', '${o.failedPayouts}'),
                        ]),
                      ),
                      const SizedBox(height: 20),
                      const SectionHeading(eyebrow: 'Where there\'s room', title: 'Crowds by destination'),
                      const SizedBox(height: 12),
                      SmartCard(
                        padding: EdgeInsets.zero,
                        child: Column(children: [
                          for (final d in o.destinations)
                            Container(
                              decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.granite100))),
                              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
                              child: Row(children: [
                                Expanded(
                                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                    Text(d.name, style: t.titleMedium),
                                    Text('${d.listings} listing${d.listings == 1 ? '' : 's'} · ${d.percent}% of comfortable capacity',
                                        style: t.bodySmall),
                                  ]),
                                ),
                                StatusPill(
                                  label: d.crowd[0].toUpperCase() + d.crowd.substring(1),
                                  bg: (_crowd[d.crowd] ?? _crowd['steady']!).$1,
                                  fg: (_crowd[d.crowd] ?? _crowd['steady']!).$2,
                                ),
                              ]),
                            ),
                        ]),
                      ),
                      const SizedBox(height: 20),
                      const SectionHeading(title: 'Waiting for you'),
                      const SizedBox(height: 12),
                      if (o.approvals.isEmpty)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 12),
                          child: Text('Nothing waiting for approval.', style: t.bodyMedium),
                        )
                      else
                        ...o.approvals.map((p) => Padding(
                              padding: const EdgeInsets.only(bottom: 12),
                              child: SmartCard(
                                onTap: p.kind == 'listing'
                                    ? () async {
                                        await Navigator.of(context)
                                            .push(MaterialPageRoute(builder: (_) => const ListingApprovalsScreen()));
                                        _loadOverviewData();
                                      }
                                    : null,
                                child: Row(
                                  children: [
                                    Container(
                                      width: 40,
                                      height: 40,
                                      decoration: const BoxDecoration(color: AppColors.goldSoft, shape: BoxShape.circle),
                                      child: Icon(p.icon, color: AppColors.goldDeep, size: 19),
                                    ),
                                    const SizedBox(width: 12),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(p.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: t.titleMedium),
                                          Text(p.subtitle, maxLines: 1, overflow: TextOverflow.ellipsis, style: t.bodySmall),
                                        ],
                                      ),
                                    ),
                                    if (p.kind == 'listing')
                                      const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppColors.granite500),
                                  ],
                                ),
                              ),
                            )),
                    ],
                  ]),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _row(BuildContext context, String label, String value) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(children: [
          Expanded(child: Text(label, style: Theme.of(context).textTheme.bodyMedium)),
          Text(value, style: const TextStyle(fontFamily: AppFonts.mono, color: AppColors.night, fontWeight: FontWeight.w500)),
        ]),
      );
}
