import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'notifications_screen.dart';

/// The host's "Today" page, laid out like the website's host portal: the date
/// over a greeting, the money figures (the first one dark), upcoming visits,
/// and the host's listings.
class OperatorDashboardScreen extends StatefulWidget {
  const OperatorDashboardScreen({super.key});

  @override
  State<OperatorDashboardScreen> createState() => _OperatorDashboardScreenState();
}

class _OperatorDashboardScreenState extends State<OperatorDashboardScreen> {
  List<Listing> _listings = [];
  List<OperatorBooking> _bookings = [];
  HostSummary? _summary;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadDashboardData();
  }

  Future<void> _loadDashboardData() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([ApiService.getHostSummary(), ApiService.getListings(), ApiService.getBookings()]);
      if (!mounted) return;
      setState(() {
        _summary = results[0] as HostSummary;
        _listings = results[1] as List<Listing>;
        _bookings = (results[2] as List<OperatorBooking>).where((b) => b.status != BookingStatus.cancelled).toList();
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String get _greeting {
    final name = _summary?.name ?? ApiService.userName;
    return name == null ? 'Mhoro' : 'Mhoro, ${name.split(' ').first}';
  }

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final upcoming = _bookings
        .where((b) => b.status == BookingStatus.confirmed && !b.date.isBefore(today))
        .toList()
      ..sort((a, b) => a.date.compareTo(b.date));
    final thisMonth = _summary?.earnedThisMonth ?? 0;
    final earned = _summary?.paidOut ?? 0;
    final awaiting = _summary?.awaiting ?? 0;
    final live = _listings.where((l) => l.status == ListingStatus.published).length;
    final t = Theme.of(context).textTheme;

    return Scaffold(
      backgroundColor: AppColors.mist,
      body: RefreshIndicator(
        color: AppColors.msasa,
        onRefresh: _loadDashboardData,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(
              child: Container(
                decoration: const FriezeDecoration(),
                padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 14, 20, 32),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const BrandWordmark(tagline: 'Host portal', size: 15),
                        const Spacer(),
                        IconButton(
                          tooltip: 'Notifications',
                          onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const NotificationsScreen())),
                          style: IconButton.styleFrom(backgroundColor: AppColors.night2),
                          icon: const Icon(Icons.notifications_none_rounded, color: Colors.white, size: 21),
                        ),
                      ],
                    ),
                    const SizedBox(height: 26),
                    Eyebrow(DateFormat('EEEE d MMMM').format(now), onDark: true),
                    const SizedBox(height: 8),
                    Text(_greeting, style: AppTheme.onDarkTextTheme.displayMedium),
                    const SizedBox(height: 6),
                    Text(
                      _error != null
                          ? _error!
                          : _loading
                          ? 'Loading your day…'
                          : upcoming.isEmpty
                              ? 'No visits booked yet. Share your listing link to get your first guests.'
                              : '${upcoming.length} visit${upcoming.length == 1 ? '' : 's'} coming up.',
                      style: AppTheme.onDarkTextTheme.bodyMedium,
                    ),
                  ],
                ),
              ),
            ),
            if (_loading)
              const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
            else
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
                sliver: SliverList(
                  delegate: SliverChildListDelegate([
                    Row(children: [
                      Expanded(
                        child: _Figure(
                          dark: true,
                          icon: Icons.hourglass_bottom_rounded,
                          label: 'Waiting to be sent',
                          value: awaiting,
                          note: 'Sent to your wallet as guests pay',
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(child: _Figure(icon: Icons.payments_outlined, label: 'Paid out so far', value: earned)),
                    ]),
                    const SizedBox(height: 10),
                    Row(children: [
                      Expanded(child: _Figure(icon: Icons.calendar_month_outlined, label: 'Earned this month', value: thisMonth)),
                      const SizedBox(width: 10),
                      Expanded(
                        child: _Figure(
                          icon: Icons.percent_rounded,
                          label: 'You keep, per \$100',
                          value: _summary?.keepPer100 ?? 0,
                        ),
                      ),
                    ]),
                    const SizedBox(height: 10),
                    Row(children: [
                      Expanded(child: _Count(icon: Icons.storefront_outlined, label: 'Live listings', value: '$live / ${_listings.length}')),
                      const SizedBox(width: 10),
                      Expanded(child: _Count(icon: Icons.event_available_outlined, label: 'Upcoming visits', value: '${upcoming.length}')),
                    ]),
                    const SizedBox(height: 18),
                    _Panel(
                      title: 'Upcoming visits',
                      child: upcoming.isEmpty
                          ? const _EmptyVisits()
                          : Column(children: [
                              for (final b in upcoming.take(5)) _VisitRow(booking: b),
                            ]),
                    ),
                    const SizedBox(height: 18),
                    _Panel(
                      title: 'Your listings',
                      child: _listings.isEmpty
                          ? Padding(
                              padding: const EdgeInsets.all(16),
                              child: Text('No listings yet. Add one from the Listings tab.', style: t.bodyMedium),
                            )
                          : Column(children: [for (final l in _listings) _ListingRow(listing: l)]),
                    ),
                  ]),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

String _money(double v) => '\$${v.toStringAsFixed(2)}';

/// A money figure card: the first one is night-green, the rest white.
class _Figure extends StatelessWidget {
  final IconData icon;
  final String label;
  final double value;
  final String? note;
  final bool dark;
  const _Figure({required this.icon, required this.label, required this.value, this.note, this.dark = false});

  @override
  Widget build(BuildContext context) {
    final labelColor = dark ? AppColors.gold : AppColors.granite700;
    final valueColor = dark ? Colors.white : AppColors.night;
    return SmartCard(
      color: dark ? AppColors.night : AppColors.spray,
      padding: const EdgeInsets.fromLTRB(14, 13, 14, 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(children: [
            Icon(icon, size: 13, color: labelColor),
            const SizedBox(width: 5),
            Expanded(
              child: Text(label.toUpperCase(),
                  style: TextStyle(fontFamily: AppFonts.body, fontSize: 10, fontWeight: FontWeight.w700, letterSpacing: 1, color: labelColor)),
            ),
          ]),
          const SizedBox(height: 8),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(_money(value), style: TextStyle(fontFamily: AppFonts.display, fontSize: 26, color: valueColor)),
          ),
          if (note != null) ...[
            const SizedBox(height: 4),
            Text(note!, style: TextStyle(fontFamily: AppFonts.body, fontSize: 11.5, color: dark ? AppColors.textOnDarkMuted : AppColors.granite700)),
          ],
        ],
      ),
    );
  }
}

class _Count extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;
  const _Count({required this.icon, required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return SmartCard(
      padding: const EdgeInsets.fromLTRB(14, 13, 14, 14),
      child: Row(children: [
        Icon(icon, size: 20, color: AppColors.msasa),
        const SizedBox(width: 10),
        Expanded(child: Text(label, style: Theme.of(context).textTheme.bodySmall)),
        Text(value, style: const TextStyle(fontFamily: AppFonts.display, fontSize: 20, color: AppColors.night)),
      ]),
    );
  }
}

/// White panel with a title bar, like the portal's "Upcoming visits" box.
class _Panel extends StatelessWidget {
  final String title;
  final Widget child;
  const _Panel({required this.title, required this.child});

  @override
  Widget build(BuildContext context) {
    return SmartCard(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
            child: Text(title, style: Theme.of(context).textTheme.titleLarge),
          ),
          const Divider(),
          child,
        ],
      ),
    );
  }
}

class _EmptyVisits extends StatelessWidget {
  const _EmptyVisits();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 26),
      child: Column(children: [
        const Icon(Icons.event_outlined, size: 34, color: AppColors.granite300),
        const SizedBox(height: 10),
        Text('Confirmed visits appear here with the guest\'s name and booking reference.',
            textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyMedium),
      ]),
    );
  }
}

class _VisitRow extends StatelessWidget {
  final OperatorBooking booking;
  const _VisitRow({required this.booking});

  @override
  Widget build(BuildContext context) {
    final b = booking;
    final t = Theme.of(context).textTheme;
    return Container(
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.granite100))),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(children: [
        Container(
          width: 46,
          padding: const EdgeInsets.symmetric(vertical: 6),
          decoration: BoxDecoration(color: AppColors.msasa100, borderRadius: BorderRadius.circular(AppShape.radiusSm)),
          child: Column(children: [
            Text(DateFormat('MMM').format(b.date).toUpperCase(),
                style: const TextStyle(fontFamily: AppFonts.body, fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.8, color: AppColors.msasa)),
            Text('${b.date.day}', style: const TextStyle(fontFamily: AppFonts.display, fontSize: 18, color: AppColors.night)),
          ]),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(b.guestName, style: t.titleMedium),
            Text('${b.listingTitle} · ${b.guests} guest${b.guests == 1 ? '' : 's'}',
                maxLines: 1, overflow: TextOverflow.ellipsis, style: t.bodySmall),
          ]),
        ),
        Text(_money(b.amount), style: const TextStyle(fontFamily: AppFonts.mono, fontSize: 13, color: AppColors.night)),
      ]),
    );
  }
}

class _ListingRow extends StatelessWidget {
  final Listing listing;
  const _ListingRow({required this.listing});

  @override
  Widget build(BuildContext context) {
    final l = listing;
    final t = Theme.of(context).textTheme;
    final isLive = l.status == ListingStatus.published;
    return Container(
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.granite100))),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(children: [
        SizedBox(width: 48, height: 48, child: PhotoBlock(photo: l.photo, height: 48, frieze: false, radius: BorderRadius.circular(AppShape.radiusSm))),
        const SizedBox(width: 12),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(l.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: t.titleMedium),
            const SizedBox(height: 3),
            Row(children: [
              StatusPill(
                label: isLive ? 'Live' : l.status.name[0].toUpperCase() + l.status.name.substring(1),
                bg: isLive ? AppColors.msasa100 : AppColors.gold50,
                fg: isLive ? AppColors.msasa : AppColors.gold700,
              ),
              const SizedBox(width: 8),
              Text('${l.bookingsCount} booking${l.bookingsCount == 1 ? '' : 's'}', style: t.bodySmall),
            ]),
          ]),
        ),
        Text(_money(l.price), style: const TextStyle(fontFamily: AppFonts.mono, fontSize: 13, color: AppColors.night)),
      ]),
    );
  }
}
