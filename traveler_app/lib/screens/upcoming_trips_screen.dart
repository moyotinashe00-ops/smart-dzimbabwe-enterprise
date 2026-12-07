import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../services/trip_store.dart';
import '../widgets/common.dart';
import 'receipt_screen.dart';

class UpcomingTripsScreen extends StatefulWidget {
  const UpcomingTripsScreen({super.key});

  @override
  State<UpcomingTripsScreen> createState() => _UpcomingTripsScreenState();
}

class _UpcomingTripsScreenState extends State<UpcomingTripsScreen> {
  List<Booking> _upcoming = [];
  List<Booking> _past = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _fetchTrips();
  }

  /// Bookings remembered on this phone, refreshed from the backend.
  Future<void> _fetchTrips() async {
    setState(() => _loading = true);
    final all = await TripStore.load();
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    bool isUpcoming(Booking b) =>
        !b.date.isBefore(today) && b.status != BookingStatus.cancelled && b.status != BookingStatus.completed;
    if (mounted) {
      setState(() {
        _upcoming = all.where(isUpcoming).toList()..sort((a, b) => a.date.compareTo(b.date));
        _past = all.where((b) => !isUpcoming(b)).toList()..sort((a, b) => b.date.compareTo(a.date));
        _loading = false;
      });
    }
  }

  /// Add a booking made on the website or another phone, by reference + email.
  Future<void> _findBooking() async {
    final ref = TextEditingController();
    final email = TextEditingController();
    final found = await showDialog<bool>(
      context: context,
      builder: (ctx) {
        String? error;
        bool busy = false;
        return StatefulBuilder(builder: (ctx, setLocal) {
          Future<void> look() async {
            setLocal(() {
              busy = true;
              error = null;
            });
            try {
              final raw = await ApiService.getBookingRaw(ref.text.trim(), email.text.trim());
              await TripStore.remember('${raw['reference']}', email.text.trim(), raw);
              if (ctx.mounted) Navigator.pop(ctx, true);
            } on ApiException catch (e) {
              setLocal(() {
                busy = false;
                error = e.message;
              });
            }
          }

          return AlertDialog(
            title: Text('Find a booking', style: Theme.of(ctx).textTheme.headlineSmall),
            content: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(
                controller: ref,
                textCapitalization: TextCapitalization.characters,
                decoration: const InputDecoration(labelText: 'Booking reference', hintText: 'SDZ-…'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: email,
                keyboardType: TextInputType.emailAddress,
                decoration: InputDecoration(labelText: 'Email used to book', errorText: error),
              ),
            ]),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Close')),
              TextButton(onPressed: busy ? null : look, child: Text(busy ? 'Looking…' : 'Find')),
            ],
          );
        });
      },
    );
    if (found == true) _fetchTrips();
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        backgroundColor: AppColors.cream,
        body: _loading
            ? const Center(child: CircularProgressIndicator(color: AppColors.gold))
            : NestedScrollView(
                headerSliverBuilder: (context, _) => [
                  SliverToBoxAdapter(
                    child: Container(
                      decoration: const FriezeDecoration(),
                      padding: const EdgeInsets.fromLTRB(20, 60, 20, 20),
                      child: Row(children: [
                        Expanded(
                          child: Text('Your trips',
                              style: Theme.of(context).textTheme.displayMedium?.copyWith(color: AppColors.textOnDark)),
                        ),
                        LinkPill(label: 'Find a booking', onTap: _findBooking, onDark: true),
                      ]),
                    ),
                  ),
                  SliverToBoxAdapter(
                    child: Container(
                      margin: const EdgeInsets.fromLTRB(20, 16, 20, 6),
                      decoration: BoxDecoration(color: AppColors.card, borderRadius: BorderRadius.circular(16)),
                      child: TabBar(
                        indicator: BoxDecoration(color: AppColors.ink, borderRadius: BorderRadius.circular(16)),
                        indicatorSize: TabBarIndicatorSize.tab,
                        dividerColor: Colors.transparent,
                        labelColor: AppColors.textOnDark,
                        unselectedLabelColor: AppColors.textOnLightMuted,
                        labelStyle: const TextStyle(fontFamily: 'HankenGrotesk', fontWeight: FontWeight.w700, fontSize: 13),
                        tabs: const [Tab(text: 'Upcoming'), Tab(text: 'Past')],
                      ),
                    ),
                  ),
                ],
                body: TabBarView(
                  children: [
                    _TripList(bookings: _upcoming, onChanged: _fetchTrips, emptyText: 'No upcoming trips yet. Go find one you love.'),
                    _TripList(bookings: _past, onChanged: _fetchTrips, emptyText: 'Past and cancelled trips show up here.'),
                  ],
                ),
              ),
      ),
    );
  }
}

class _TripList extends StatelessWidget {
  final List<Booking> bookings;
  final VoidCallback onChanged;
  final String emptyText;
  const _TripList({required this.bookings, required this.emptyText, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    if (bookings.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Text(emptyText, textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyMedium),
        ),
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 110),
      itemCount: bookings.length,
      separatorBuilder: (_, __) => const SizedBox(height: 14),
      itemBuilder: (_, i) {
        final b = bookings[i];
        final statusColors = switch (b.status) {
          BookingStatus.confirmed => (AppColors.success.withValues(alpha: 0.15), AppColors.success),
          BookingStatus.pending => (AppColors.gold.withValues(alpha: 0.18), AppColors.goldDeep),
          BookingStatus.completed => (AppColors.line.withValues(alpha: 0.5), AppColors.textOnLightMuted),
          BookingStatus.cancelled => (AppColors.red50, AppColors.red),
        };
        return SmartCard(
          onTap: () async {
            await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ReceiptScreen(booking: b)));
            onChanged();
          },
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  SizedBox(width: 60, height: 60, child: PhotoBlock(photo: b.experience.photo, imageUrl: b.experience.imageUrl, height: 60, frieze: false)),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(b.experience.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleMedium),
                        const SizedBox(height: 4),
                        Text(DateFormat('EEE, MMM d, yyyy').format(b.date), style: Theme.of(context).textTheme.bodySmall),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  StatusPill(
                    label: b.status.name[0].toUpperCase() + b.status.name.substring(1),
                    bg: statusColors.$1,
                    fg: statusColors.$2,
                  ),
                  Text('\$${b.totalPaid.toStringAsFixed(2)}',
                      style: const TextStyle(color: AppColors.textOnLight, fontWeight: FontWeight.w800, fontSize: 13, fontFamily: 'HankenGrotesk')),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}
