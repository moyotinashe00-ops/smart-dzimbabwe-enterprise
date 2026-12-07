import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'reservation_dates_screen.dart';

class ListingDetailScreen extends StatefulWidget {
  final String experienceId;
  final Experience? initialExperience;
  const ListingDetailScreen({super.key, required this.experienceId, this.initialExperience});

  @override
  State<ListingDetailScreen> createState() => _ListingDetailScreenState();
}

class _ListingDetailScreenState extends State<ListingDetailScreen> {
  Experience? _experience;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    // Show the card's copy straight away; the full listing (blocked dates,
    // host share, reviews) replaces it once it arrives.
    _experience = widget.initialExperience;
    _fetchExperience();
  }

  Future<void> _fetchExperience() async {
    if (_experience == null) setState(() => _loading = true);
    final data = await ApiService.getExperienceById(widget.experienceId);
    if (mounted) {
      setState(() {
        _experience = data ?? _experience;
        _loading = false;
      });
    }
  }

  void _showMapDialog(BuildContext context, Experience e) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.card,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: Row(
          children: [
            const Icon(Icons.map_rounded, color: AppColors.goldDeep),
            const SizedBox(width: 10),
            Expanded(child: Text('Location & Map', style: Theme.of(context).textTheme.headlineSmall)),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              height: 180,
              width: double.infinity,
              decoration: BoxDecoration(
                color: AppColors.ink,
                borderRadius: BorderRadius.circular(14),
              ),
              child: Stack(
                alignment: Alignment.center,
                children: [
                  const Icon(Icons.terrain_rounded, size: 64, color: AppColors.lineOnDark),
                  Positioned(
                    top: 12,
                    left: 12,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(color: AppColors.inkPanel, borderRadius: BorderRadius.circular(10)),
                      child: Text(e.location, style: AppTheme.onDarkTextTheme.bodySmall),
                    ),
                  ),
                  const Center(
                    child: Icon(Icons.location_pin, color: AppColors.gold, size: 40),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),
            Text(e.title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 4),
            Text('Destination region: ${e.location}', style: Theme.of(context).textTheme.bodyMedium),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close', style: TextStyle(color: AppColors.textOnLightMuted, fontFamily: 'HankenGrotesk', fontWeight: FontWeight.w700)),
          ),
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.ink, foregroundColor: AppColors.textOnDark),
            onPressed: () {
              Navigator.pop(ctx);
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Opening GPS Navigation & Directions...', style: TextStyle(fontFamily: 'HankenGrotesk')), backgroundColor: AppColors.success),
              );
            },
            icon: const Icon(Icons.directions_rounded, size: 16, color: AppColors.gold),
            label: const Text('Get directions', style: TextStyle(fontFamily: 'HankenGrotesk', fontWeight: FontWeight.w700)),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Scaffold(
        backgroundColor: AppColors.cream,
        body: Center(child: CircularProgressIndicator(color: AppColors.gold)),
      );
    }

    final e = _experience;
    if (e == null) {
      return Scaffold(
        backgroundColor: AppColors.cream,
        appBar: AppBar(backgroundColor: AppColors.ink, elevation: 0),
        body: const Center(child: Text('Experience details not found.')),
      );
    }

    final t = Theme.of(context).textTheme;
    final crowd = CrowdPill.parse(e.crowd);
    return Scaffold(
      backgroundColor: AppColors.mist,
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            pinned: true,
            expandedHeight: 300,
            backgroundColor: AppColors.night,
            leading: Padding(
              padding: const EdgeInsets.all(8),
              child: _RoundIcon(icon: Icons.arrow_back_rounded, label: 'Back', onTap: () => Navigator.pop(context)),
            ),
            actions: [
              Padding(
                padding: const EdgeInsets.all(8),
                child: _RoundIcon(icon: Icons.map_outlined, label: 'Map', onTap: () => _showMapDialog(context, e)),
              ),
            ],
            flexibleSpace: FlexibleSpaceBar(
              background: PhotoBlock(photo: e.photo, imageUrl: e.imageUrl, height: 300, radius: BorderRadius.zero),
            ),
          ),
          SliverToBoxAdapter(
            child: ColoredBox(
              color: AppColors.spray,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 22),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _KindChip(label: e.category, icon: e.photo.icon),
                    const SizedBox(height: 12),
                    Text(e.title, style: t.displayMedium),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 14,
                      runSpacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        _Fact(icon: Icons.place_outlined, text: e.location),
                        if (e.reviewCount > 0)
                          RatingBadge(rating: e.rating, reviews: e.reviewCount)
                        else
                          const StatusPill(label: 'New', bg: AppColors.gold50, fg: AppColors.gold700),
                        if (crowd != null) CrowdPill(level: crowd, onPhoto: false),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
          SliverPadding(
            padding: const EdgeInsets.fromLTRB(20, 26, 20, 28),
            sliver: SliverList(
              delegate: SliverChildListDelegate([
                Text('About this experience', style: t.headlineMedium),
                const SizedBox(height: 10),
                Text(e.description, style: t.bodyLarge),
                const SizedBox(height: 12),
                _Fact(icon: Icons.schedule_rounded, text: e.durationLabel),
                const SizedBox(height: 6),
                _Fact(icon: Icons.group_outlined, text: 'Up to ${e.maxGuests} guest${e.maxGuests == 1 ? '' : 's'}'),
                if (e.hostSharePercent != null) ...[
                  const SizedBox(height: 6),
                  _Fact(icon: Icons.volunteer_activism_outlined, text: '${e.hostSharePercent}% of what you pay goes to your host'),
                ],
                if (e.highlights.isNotEmpty) ...[
                  const SizedBox(height: 24),
                  const Divider(),
                  const SizedBox(height: 24),
                  Text("What's included", style: t.headlineMedium),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: e.highlights.map((h) => _Included(text: h)).toList(),
                  ),
                ],
                const SizedBox(height: 24),
                const Divider(),
                const SizedBox(height: 24),
                Text('Your host', style: t.headlineMedium),
                const SizedBox(height: 12),
                SmartCard(
                  child: Row(
                    children: [
                      CircleAvatar(
                        radius: 26,
                        backgroundColor: AppColors.msasa,
                        child: Text(_initials(e.operatorName),
                            style: const TextStyle(fontFamily: AppFonts.display, color: Colors.white, fontSize: 18)),
                      ),
                      const SizedBox(width: 14),
                      Expanded(child: Text(e.operatorName, style: t.titleLarge)),
                    ],
                  ),
                ),
              ]),
            ),
          ),
        ],
      ),
      bottomNavigationBar: Container(
        decoration: const BoxDecoration(
          color: AppColors.spray,
          border: Border(top: BorderSide(color: AppColors.granite100)),
        ),
        child: SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
            child: Row(
              children: [
                Expanded(child: PriceTag(amount: e.pricePerPerson, size: 26)),
                const SizedBox(width: 14),
                PrimaryButton(
                  label: 'Reserve',
                  expand: false,
                  onPressed: () => Navigator.of(context)
                      .push(MaterialPageRoute(builder: (_) => ReservationDatesScreen(experience: e))),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  static String _initials(String name) {
    final parts = name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
    if (parts.isEmpty) return '?';
    return (parts.first[0] + (parts.length > 1 ? parts.last[0] : '')).toUpperCase();
  }
}

/// "Homestay / Accommodation" style chip: soft green with an icon.
class _KindChip extends StatelessWidget {
  final String label;
  final IconData icon;
  const _KindChip({required this.label, required this.icon});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: AppColors.msasa100, borderRadius: BorderRadius.circular(AppShape.pill)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 14, color: AppColors.msasa),
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(fontFamily: AppFonts.body, fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.msasa)),
      ]),
    );
  }
}

class _Fact extends StatelessWidget {
  final IconData icon;
  final String text;
  const _Fact({required this.icon, required this.text});

  @override
  Widget build(BuildContext context) {
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Icon(icon, size: 16, color: AppColors.granite500),
      const SizedBox(width: 5),
      Flexible(child: Text(text, style: Theme.of(context).textTheme.bodyMedium)),
    ]);
  }
}

/// One "What's included" tile: white, hairline border, green check.
class _Included extends StatelessWidget {
  final String text;
  const _Included({required this.text});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: AppColors.spray,
        borderRadius: BorderRadius.circular(AppShape.radiusSm),
        border: Border.all(color: AppColors.granite100),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        const Icon(Icons.check_circle_outline_rounded, size: 17, color: AppColors.msasa600),
        const SizedBox(width: 8),
        Flexible(
          child: Text(text,
              style: const TextStyle(fontFamily: AppFonts.body, fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.inkText)),
        ),
      ]),
    );
  }
}

class _RoundIcon extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  const _RoundIcon({required this.icon, required this.label, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.night.withValues(alpha: 0.72),
      shape: const CircleBorder(),
      child: IconButton(
        tooltip: label,
        onPressed: onTap,
        icon: Icon(icon, color: Colors.white, size: 19),
      ),
    );
  }
}
