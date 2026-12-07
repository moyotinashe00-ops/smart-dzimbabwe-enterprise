import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../services/trip_store.dart';
import '../widgets/common.dart';

/// "Share your experience": a guest reviews a trip they paid for. Reviews made
/// here carry the website's verified-stay badge.
class RecordExperienceScreen extends StatefulWidget {
  const RecordExperienceScreen({super.key});

  @override
  State<RecordExperienceScreen> createState() => _RecordExperienceScreenState();
}

class _RecordExperienceScreenState extends State<RecordExperienceScreen> {
  List<Booking> _trips = [];
  bool _loading = true;
  Booking? _chosen;
  int _rating = 5;
  final _text = TextEditingController();
  bool _sending = false;
  final Set<String> _done = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final all = await TripStore.load();
    if (!mounted) return;
    setState(() {
      _trips = all.where((b) => b.status == BookingStatus.confirmed || b.status == BookingStatus.completed).toList();
      _chosen = _trips.isEmpty ? null : _trips.first;
      _loading = false;
    });
  }

  Future<void> _send() async {
    final b = _chosen;
    if (b == null) return;
    if (_text.text.trim().length < 10) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Write a sentence or two about how it went.')));
      return;
    }
    setState(() => _sending = true);
    try {
      final msg = await ApiService.reviewBooking(b.reference, b.email, rating: _rating, text: _text.text.trim());
      if (!mounted) return;
      setState(() {
        _done.add(b.reference);
        _text.clear();
        _rating = 5;
      });
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: AppColors.mist,
      body: RefreshIndicator(
        color: AppColors.msasa,
        onRefresh: _load,
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            Container(
              decoration: const FriezeDecoration(),
              padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 24, 20, 30),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Eyebrow('From guests', onDark: true),
                const SizedBox(height: 8),
                Text('Share your experience', style: AppTheme.onDarkTextTheme.displayMedium),
                const SizedBox(height: 6),
                Text('Your review helps other travellers and the host. It shows a verified-stay badge.',
                    style: AppTheme.onDarkTextTheme.bodyMedium),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
              child: _loading
                  ? const Padding(padding: EdgeInsets.only(top: 40), child: Center(child: CircularProgressIndicator()))
                  : _trips.isEmpty
                      ? Text('Once you have paid for a trip, you can review it here.', style: t.bodyMedium)
                      : Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                          Text('Which trip?', style: t.titleMedium),
                          const SizedBox(height: 10),
                          for (final b in _trips) ...[
                            SmartCard(
                              color: _chosen?.reference == b.reference ? AppColors.night : AppColors.spray,
                              onTap: () => setState(() => _chosen = b),
                              padding: const EdgeInsets.all(12),
                              child: Row(children: [
                                SizedBox(
                                  width: 48,
                                  height: 48,
                                  child: PhotoBlock(
                                      photo: b.experience.photo,
                                      imageUrl: b.experience.imageUrl,
                                      height: 48,
                                      frieze: false,
                                      radius: BorderRadius.circular(AppShape.radiusSm)),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                    Text(b.experience.title,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: (_chosen?.reference == b.reference ? AppTheme.onDarkTextTheme : t).titleMedium),
                                    Text(DateFormat('d MMM yyyy').format(b.date),
                                        style: (_chosen?.reference == b.reference ? AppTheme.onDarkTextTheme : t).bodySmall),
                                  ]),
                                ),
                                if (_done.contains(b.reference))
                                  const Icon(Icons.check_circle_rounded, color: AppColors.gold, size: 20),
                              ]),
                            ),
                            const SizedBox(height: 8),
                          ],
                          const SizedBox(height: 12),
                          Text('Your rating', style: t.titleMedium),
                          Row(children: [
                            for (var i = 1; i <= 5; i++)
                              IconButton(
                                tooltip: '$i star${i == 1 ? '' : 's'}',
                                onPressed: () => setState(() => _rating = i),
                                icon: Icon(i <= _rating ? Icons.star_rounded : Icons.star_outline_rounded,
                                    color: AppColors.gold, size: 32),
                              ),
                          ]),
                          const SizedBox(height: 6),
                          TextField(
                            controller: _text,
                            minLines: 4,
                            maxLines: 8,
                            maxLength: 2000,
                            textCapitalization: TextCapitalization.sentences,
                            decoration: const InputDecoration(
                              labelText: 'How did it go?',
                              alignLabelWithHint: true,
                              hintText: 'In English, chiShona or isiNdebele',
                            ),
                          ),
                          const SizedBox(height: 10),
                          PrimaryButton(label: 'Post review', loading: _sending, onPressed: _send),
                        ]),
            ),
          ],
        ),
      ),
    );
  }
}
