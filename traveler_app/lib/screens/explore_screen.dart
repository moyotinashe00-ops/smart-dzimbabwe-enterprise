import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'listing_detail_screen.dart';

/// The very first thing a traveler sees: no splash, no login, no onboarding
/// gate. Laid out like the website's home page: the night-green hero with the
/// search card, the gold frieze, then the hosts as cards.
class ExploreScreen extends StatefulWidget {
  const ExploreScreen({super.key});

  @override
  State<ExploreScreen> createState() => _ExploreScreenState();
}

class _ExploreScreenState extends State<ExploreScreen> {
  String _category = 'All';
  String _query = '';
  List<Experience> _experiences = [];
  bool _loading = true;

  static const categories = ['All', 'Wildlife', 'Heritage', 'Adventure', 'Culture', 'Water & Falls'];

  @override
  void initState() {
    super.initState();
    _fetchExperiences();
  }

  Future<void> _fetchExperiences() async {
    setState(() => _loading = true);
    final data = await ApiService.getExperiences(category: _category, query: _query);
    if (mounted) {
      setState(() {
        _experiences = data;
        _loading = false;
      });
    }
  }

  void _onCategoryChanged(String cat) {
    setState(() => _category = cat);
    _fetchExperiences();
  }

  void _onQueryChanged(String q) {
    setState(() => _query = q);
    _fetchExperiences();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: RefreshIndicator(
        color: AppColors.msasa,
        onRefresh: _fetchExperiences,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(child: _Hero(onQuery: _onQueryChanged)),
            const SliverToBoxAdapter(child: ColoredBox(color: AppColors.night, child: Frieze())),
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 30, 20, 16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Eyebrow('Hosts worth the drive'),
                    const SizedBox(height: 8),
                    Text('Book straight from the community', style: Theme.of(context).textTheme.displayMedium),
                    const SizedBox(height: 8),
                    Text('Ranked on reviews and how busy each place is, never on who pays for placement.',
                        style: Theme.of(context).textTheme.bodyMedium),
                  ],
                ),
              ),
            ),
            SliverToBoxAdapter(
              child: SizedBox(
                height: 42,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  itemCount: categories.length,
                  separatorBuilder: (_, __) => const SizedBox(width: 8),
                  itemBuilder: (_, i) {
                    final c = categories[i];
                    return PillTag(label: c == 'All' ? 'Any experience' : c, selected: c == _category, onTap: () => _onCategoryChanged(c));
                  },
                ),
              ),
            ),
            const SliverToBoxAdapter(child: SizedBox(height: 18)),
            if (_loading)
              const SliverFillRemaining(
                hasScrollBody: false,
                child: Padding(
                  padding: EdgeInsets.only(top: 40),
                  child: Align(alignment: Alignment.topCenter, child: CircularProgressIndicator()),
                ),
              )
            else if (_experiences.isEmpty)
              SliverFillRemaining(hasScrollBody: false, child: _Empty(onRetry: _fetchExperiences))
            else
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
                sliver: SliverList.separated(
                  itemCount: _experiences.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 18),
                  itemBuilder: (_, i) => ExperienceCard(experience: _experiences[i]),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Night-green hero with the website's headline and its two-part search card.
class _Hero extends StatelessWidget {
  final ValueChanged<String> onQuery;
  const _Hero({required this.onQuery});

  @override
  Widget build(BuildContext context) {
    final t = AppTheme.onDarkTextTheme;
    return Container(
      decoration: const BoxDecoration(
        gradient: RadialGradient(
          center: Alignment(-0.6, -0.9),
          radius: 1.4,
          colors: [Color(0xFF2B4F45), AppColors.night2, AppColors.night],
          stops: [0, 0.45, 1],
        ),
      ),
      padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 14, 20, 28),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const BrandWordmark(),
          const SizedBox(height: 34),
          const Eyebrow('From Mosi-oa-Tunya to Dzimba dza Mabwe', onDark: true),
          const SizedBox(height: 12),
          Text.rich(
            TextSpan(children: [
              const TextSpan(text: 'Zimbabwe, hosted by the people who '),
              TextSpan(text: 'live here', style: t.displayLarge?.copyWith(color: AppColors.gold)),
              const TextSpan(text: '.'),
            ]),
            style: t.displayLarge,
          ),
          const SizedBox(height: 14),
          Text(
            'Stay with families, walk with local guides, learn from artisans. Pay by EcoCash, OneMoney, InnBucks or card, and at least 90% goes straight to your host.',
            style: t.bodyLarge?.copyWith(color: Colors.white.withValues(alpha: 0.86), fontSize: 15),
          ),
          const SizedBox(height: 22),
          _SearchCard(onQuery: onQuery),
        ],
      ),
    );
  }
}

class _SearchCard extends StatefulWidget {
  final ValueChanged<String> onQuery;
  const _SearchCard({required this.onQuery});

  @override
  State<_SearchCard> createState() => _SearchCardState();
}

class _SearchCardState extends State<_SearchCard> {
  final _controller = TextEditingController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    FocusScope.of(context).unfocus();
    widget.onQuery(_controller.text.trim());
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(AppShape.radius),
        boxShadow: AppShape.shadow2,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(10, 6, 10, 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('WHERE OR WHAT',
                    style: TextStyle(
                        fontFamily: AppFonts.body,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 1.2,
                        color: AppColors.granite500)),
                TextField(
                  controller: _controller,
                  textInputAction: TextInputAction.search,
                  onSubmitted: (_) => _submit(),
                  style: const TextStyle(fontFamily: AppFonts.body, fontSize: 15.5, color: AppColors.inkText),
                  decoration: const InputDecoration(
                    isDense: true,
                    filled: false,
                    contentPadding: EdgeInsets.symmetric(vertical: 8),
                    border: InputBorder.none,
                    enabledBorder: InputBorder.none,
                    focusedBorder: InputBorder.none,
                    hintText: 'Anywhere in Zimbabwe, any experience',
                  ),
                  onTapOutside: (_) => FocusScope.of(context).unfocus(),
                ),
              ],
            ),
          ),
          PrimaryButton(label: 'Find hosts', icon: Icons.search_rounded, onPressed: _submit),
        ],
      ),
    );
  }
}

class _Empty extends StatelessWidget {
  final Future<void> Function() onRetry;
  const _Empty({required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
      child: Column(
        children: [
          const Icon(Icons.travel_explore_rounded, size: 40, color: AppColors.granite300),
          const SizedBox(height: 12),
          Text('No hosts to show yet', style: Theme.of(context).textTheme.titleLarge, textAlign: TextAlign.center),
          const SizedBox(height: 6),
          Text('Check your connection, or try another kind of experience.',
              style: Theme.of(context).textTheme.bodyMedium, textAlign: TextAlign.center),
          const SizedBox(height: 16),
          SizedBox(width: 160, child: GhostButton(label: 'Try again', onPressed: onRetry)),
        ],
      ),
    );
  }
}

/// A listing card as on the website: photo with the category chip and crowd
/// level, then place, title, host and length, a dashed rule, price and rating.
class ExperienceCard extends StatelessWidget {
  final Experience experience;
  const ExperienceCard({super.key, required this.experience});

  String get _duration {
    final h = experience.durationHours;
    if (h >= 20) return '${(h / 24).round()} night${h >= 36 ? 's' : ''}';
    if (h >= 7) return 'Full day';
    if (h >= 4) return 'Half day';
    return '$h hour${h == 1 ? '' : 's'}';
  }

  @override
  Widget build(BuildContext context) {
    final e = experience;
    final t = Theme.of(context).textTheme;
    return SmartCard(
      padding: EdgeInsets.zero,
      onTap: () => Navigator.of(context)
          .push(MaterialPageRoute(builder: (_) => ListingDetailScreen(experienceId: e.id, initialExperience: e))),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          AspectRatio(
            aspectRatio: 4 / 3,
            child: Stack(
              fit: StackFit.expand,
              children: [
                PhotoBlock(photo: e.photo, imageUrl: e.imageUrl, radius: BorderRadius.zero),
                Positioned(left: 12, top: 12, child: PhotoChip(label: e.category, icon: e.photo.icon)),
                if (CrowdPill.parse(e.crowd) case final level?)
                  Positioned(right: 12, top: 12, child: CrowdPill(level: level)),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(e.location.toUpperCase(),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontFamily: AppFonts.body,
                        color: AppColors.msasa600,
                        fontSize: 11.5,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 1.3)),
                const SizedBox(height: 6),
                Text(e.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: t.headlineSmall),
                const SizedBox(height: 8),
                Wrap(spacing: 12, runSpacing: 4, children: [
                  _Meta(icon: Icons.person_outline_rounded, text: e.operatorName),
                  _Meta(icon: Icons.schedule_rounded, text: _duration),
                ]),
                const SizedBox(height: 14),
                const DashedRule(),
                const SizedBox(height: 12),
                Row(
                  children: [
                    PriceTag(amount: e.pricePerPerson),
                    const Spacer(),
                    if (e.reviewCount > 0)
                      RatingBadge(rating: e.rating, reviews: e.reviewCount)
                    else
                      const StatusPill(label: 'New', bg: AppColors.gold50, fg: AppColors.gold700),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Meta extends StatelessWidget {
  final IconData icon;
  final String text;
  const _Meta({required this.icon, required this.text});

  @override
  Widget build(BuildContext context) {
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Icon(icon, size: 14, color: AppColors.granite500),
      const SizedBox(width: 4),
      Text(text, style: Theme.of(context).textTheme.bodySmall),
    ]);
  }
}
