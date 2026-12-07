import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';

class BookingsManagementScreen extends StatefulWidget {
  final bool isAdmin;
  const BookingsManagementScreen({super.key, this.isAdmin = false});

  @override
  State<BookingsManagementScreen> createState() => _BookingsManagementScreenState();
}

class _BookingsManagementScreenState extends State<BookingsManagementScreen> {
  String _filter = 'All';
  final _filters = const ['All', 'Pending', 'Confirmed', 'Completed', 'Cancelled'];

  List<OperatorBooking> _allBookings = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _fetchBookings();
  }

  String? _error;

  Future<void> _fetchBookings() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await ApiService.getBookings();
      if (mounted) setState(() => _allBookings = data);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  /// After the visit: tell the platform it happened (confirmed → completed).
  Future<void> _complete(OperatorBooking b) async {
    try {
      await ApiService.completeBooking(b.id);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('${b.guestName}\'s visit marked as completed.')));
      _fetchBookings();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  List<OperatorBooking> get _filtered {
    if (_filter == 'All') return _allBookings;
    return _allBookings.where((b) => b.status.name.toLowerCase() == _filter.toLowerCase()).toList();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.cream,
      body: CustomScrollView(
        slivers: [
          SliverToBoxAdapter(
            child: Container(
              decoration: const FriezeDecoration(),
              padding: const EdgeInsets.fromLTRB(20, 56, 20, 20),
              child: Text(widget.isAdmin ? 'Booking oversight' : 'Booking management',
                  style: Theme.of(context).textTheme.displayMedium?.copyWith(color: AppColors.textOnDark)),
            ),
          ),
          SliverToBoxAdapter(
            child: SizedBox(
              height: 54,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
                itemCount: _filters.length,
                separatorBuilder: (_, __) => const SizedBox(width: 8),
                itemBuilder: (_, i) {
                  final f = _filters[i];
                  final selected = f == _filter;
                  return GestureDetector(
                    onTap: () => setState(() => _filter = f),
                    child: Container(
                      alignment: Alignment.center,
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                      decoration: BoxDecoration(
                        color: selected ? AppColors.ink : AppColors.card,
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: selected ? AppColors.ink : AppColors.line),
                      ),
                      child: Text(f,
                          style: TextStyle(
                              color: selected ? AppColors.textOnDark : AppColors.textOnLightMuted,
                              fontWeight: FontWeight.w700,
                              fontSize: 12.5,
                              fontFamily: 'HankenGrotesk')),
                    ),
                  );
                },
              ),
            ),
          ),
          if (_loading)
            const SliverFillRemaining(
              child: Center(child: CircularProgressIndicator(color: AppColors.gold)),
            )
          else if (_filtered.isEmpty)
            SliverFillRemaining(
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Text(_error ?? 'No bookings here yet.',
                      textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyMedium),
                ),
              ),
            )
          else
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(20, 4, 20, 110),
              sliver: SliverList.separated(
                itemCount: _filtered.length,
                separatorBuilder: (_, __) => const SizedBox(height: 12),
                itemBuilder: (_, i) {
                  final b = _filtered[i];
                  final colors = switch (b.status) {
                    BookingStatus.confirmed => (AppColors.success.withValues(alpha: 0.15), AppColors.success),
                    BookingStatus.pending => (AppColors.gold.withValues(alpha: 0.18), AppColors.goldDeep),
                    BookingStatus.completed => (AppColors.line.withValues(alpha: 0.5), AppColors.textOnLightMuted),
                    BookingStatus.cancelled => (AppColors.danger.withValues(alpha: 0.14), AppColors.danger),
                  };
                  return SmartCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(child: Text(b.listingTitle, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleMedium)),
                            StatusPill(label: b.status.name[0].toUpperCase() + b.status.name.substring(1), bg: colors.$1, fg: colors.$2),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Row(children: [
                          const Icon(Icons.person_outline_rounded, size: 14, color: AppColors.textOnLightMuted),
                          const SizedBox(width: 4),
                          Text(b.guestName, style: Theme.of(context).textTheme.bodyMedium),
                          const SizedBox(width: 14),
                          const Icon(Icons.calendar_today_outlined, size: 13, color: AppColors.textOnLightMuted),
                          const SizedBox(width: 4),
                          Text(DateFormat('MMM d').format(b.date), style: Theme.of(context).textTheme.bodyMedium),
                        ]),
                        const Padding(padding: EdgeInsets.symmetric(vertical: 10), child: Divider(height: 1)),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text('${b.guests} guest${b.guests > 1 ? 's' : ''}', style: Theme.of(context).textTheme.bodySmall),
                            Text('\$${b.amount.toStringAsFixed(2)}', style: Theme.of(context).textTheme.titleMedium),
                          ],
                        ),
                        if (b.status == BookingStatus.confirmed && !b.date.isAfter(DateTime.now())) ...[
                          const SizedBox(height: 10),
                          Align(
                            alignment: Alignment.centerRight,
                            child: LinkPill(label: 'Mark visit completed', onTap: () => _complete(b)),
                          ),
                        ],
                      ],
                    ),
                  );
                },
              ),
            ),
        ],
      ),
    );
  }
}
