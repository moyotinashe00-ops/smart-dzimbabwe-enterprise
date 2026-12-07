import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';

/// Create or edit a listing. Passing an existing [listing] pre-fills the
/// form for editing; omit it to create a new one. A new listing can start from
/// the host's own words: the backend drafts the title, price and highlights,
/// the same way the website's "new listing by voice" does.
class AddEditListingScreen extends StatefulWidget {
  final Listing? listing;
  const AddEditListingScreen({super.key, this.listing});

  @override
  State<AddEditListingScreen> createState() => _AddEditListingScreenState();
}

class _AddEditListingScreenState extends State<AddEditListingScreen> {
  late final _title = TextEditingController(text: widget.listing?.title ?? '');
  late final _price = TextEditingController(text: widget.listing == null ? '' : widget.listing!.price.toStringAsFixed(2));
  late final _description = TextEditingController(text: widget.listing?.description ?? '');
  late final _highlights = TextEditingController(text: widget.listing?.highlights.join(', ') ?? '');
  late final _duration = TextEditingController(text: widget.listing?.duration ?? '');
  late final _story = TextEditingController();
  late String _type = widget.listing?.serviceType ?? 'homestay';
  late int _maxGuests = widget.listing?.maxGuests ?? 8;
  late bool _published = widget.listing == null || widget.listing!.status != ListingStatus.draft;
  final List<XFile> _newPhotos = [];
  Map<String, String> _errors = {};
  bool _saving = false;
  bool _drafting = false;

  static const _types = {
    'homestay': 'Homestay',
    'guide': 'Local Guide',
    'artisan': 'Craft',
    'experience': 'Cultural Experience',
    'other': 'Other',
  };

  @override
  void dispose() {
    for (final c in [_title, _price, _description, _highlights, _duration, _story]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _draft() async {
    FocusScope.of(context).unfocus();
    setState(() => _drafting = true);
    try {
      final d = await ApiService.draftListing(_story.text.trim());
      if (!mounted) return;
      setState(() {
        _title.text = '${d['title'] ?? ''}';
        _description.text = '${d['description'] ?? ''}';
        _price.text = ((d['price'] as num?) ?? 0).toStringAsFixed(2);
        _highlights.text = (d['highlights'] as List? ?? []).join(', ');
        final t = '${d['serviceType'] ?? 'other'}';
        _type = _types.containsKey(t) ? t : 'other';
      });
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Draft written. Check it and change anything.')));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _drafting = false);
    }
  }

  Future<void> _pickPhotos() async {
    final picked = await ImagePicker().pickMultiImage(imageQuality: 85, maxWidth: 2000);
    if (picked.isNotEmpty) setState(() => _newPhotos.addAll(picked));
  }

  Future<void> _save() async {
    FocusScope.of(context).unfocus();
    final price = double.tryParse(_price.text.trim().replaceAll(',', '.')) ?? 0;
    final draft = Listing(
      id: widget.listing?.id ?? '',
      title: _title.text.trim(),
      location: widget.listing?.location ?? '',
      category: _types[_type] ?? 'Experience',
      price: price,
      status: _published ? ListingStatus.published : ListingStatus.draft,
      bookingsCount: widget.listing?.bookingsCount ?? 0,
      rating: widget.listing?.rating ?? 0,
      photo: widget.listing?.photo ?? const PlaceholderPhoto([Color(0xFF2C6B54), Color(0xFF0B2A20)], Icons.storefront_outlined),
      description: _description.text.trim(),
      highlights: _highlights.text.split(',').map((h) => h.trim()).where((h) => h.isNotEmpty).toList(),
      duration: _duration.text.trim(),
      maxGuests: _maxGuests,
      serviceType: _type,
    );
    setState(() {
      _saving = true;
      _errors = {};
    });
    try {
      var saved = widget.listing == null ? await ApiService.createListing(draft) : await ApiService.updateListing(draft);
      final wasActive = widget.listing == null || widget.listing!.status != ListingStatus.draft;
      if (_published != wasActive || (widget.listing == null && !_published)) {
        saved = await ApiService.setListingActive(saved.id, _published);
      }
      if (_newPhotos.isNotEmpty) {
        saved = await ApiService.uploadListingPhotos(saved.id, _newPhotos.map((p) => p.path).toList());
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(saved.status == ListingStatus.pending
            ? 'Sent for review. It goes live once the platform team has checked it.'
            : saved.status == ListingStatus.published
                ? 'Saved. Your listing is live and bookable.'
                : 'Saved as a draft. Guests can\'t see it yet.'),
      ));
      Navigator.pop(context, saved);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _errors = e.fields);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _delete() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete this listing?'),
        content: const Text('A listing with bookings is hidden instead, so your records stay.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Keep it')),
          TextButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Delete', style: TextStyle(color: AppColors.red))),
        ],
      ),
    );
    if (ok != true) return;
    try {
      final msg = await ApiService.deleteListing(widget.listing!.id);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final editing = widget.listing != null;
    final t = Theme.of(context).textTheme;
    final existing = widget.listing?.photos ?? const <String>[];
    return Scaffold(
      backgroundColor: AppColors.mist,
      appBar: AppBar(
        title: Text(editing ? 'Edit listing' : 'New listing'),
        actions: [
          if (editing) IconButton(tooltip: 'Delete', onPressed: _delete, icon: const Icon(Icons.delete_outline_rounded)),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
        children: [
          if (!editing) ...[
            SmartCard(
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                const Eyebrow('Say what you offer'),
                const SizedBox(height: 8),
                Text('Describe it in your own words (English, chiShona or isiNdebele) and we write the listing for you.',
                    style: t.bodyMedium),
                const SizedBox(height: 10),
                TextField(
                  controller: _story,
                  minLines: 3,
                  maxLines: 6,
                  decoration: const InputDecoration(
                    hintText: 'e.g. I host guests in a thatched rondavel near Great Zimbabwe. \$35 a night with breakfast.',
                  ),
                ),
                const SizedBox(height: 10),
                PrimaryButton(label: 'Write my listing', icon: Icons.auto_awesome_rounded, loading: _drafting, onPressed: _draft),
              ]),
            ),
            const SizedBox(height: 22),
          ],
          Text('Photos', style: t.titleMedium),
          const SizedBox(height: 8),
          SizedBox(
            height: 92,
            child: ListView(
              scrollDirection: Axis.horizontal,
              children: [
                for (final url in existing)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(AppShape.radiusSm),
                      child: Image.network(url, width: 92, height: 92, fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) => const SizedBox(width: 92, height: 92)),
                    ),
                  ),
                for (final p in _newPhotos)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: Stack(children: [
                      Container(
                        width: 92,
                        height: 92,
                        decoration: BoxDecoration(color: AppColors.msasa100, borderRadius: BorderRadius.circular(AppShape.radiusSm)),
                        alignment: Alignment.center,
                        child: const Icon(Icons.image_outlined, color: AppColors.msasa),
                      ),
                      Positioned(
                        right: 0,
                        top: 0,
                        child: IconButton(
                          tooltip: 'Remove',
                          icon: const Icon(Icons.close_rounded, size: 18),
                          onPressed: () => setState(() => _newPhotos.remove(p)),
                        ),
                      ),
                    ]),
                  ),
                InkWell(
                  onTap: _pickPhotos,
                  borderRadius: BorderRadius.circular(AppShape.radiusSm),
                  child: Container(
                    width: 92,
                    height: 92,
                    decoration: BoxDecoration(
                      color: AppColors.spray,
                      borderRadius: BorderRadius.circular(AppShape.radiusSm),
                      border: Border.all(color: AppColors.granite300),
                    ),
                    child: const Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      Icon(Icons.add_photo_alternate_outlined, color: AppColors.granite700),
                      SizedBox(height: 4),
                      Text('Add', style: TextStyle(fontFamily: AppFonts.body, fontWeight: FontWeight.w700, fontSize: 12)),
                    ]),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 6),
          Text('Listings with a good main photo get far more bookings.', style: t.bodySmall),
          const SizedBox(height: 18),
          TextField(controller: _title, decoration: InputDecoration(labelText: 'Title', errorText: _errors['title'])),
          const SizedBox(height: 12),
          TextField(
            controller: _price,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(labelText: 'Price per person (USD)', prefixText: '\$ ', errorText: _errors['price']),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _description,
            minLines: 4,
            maxLines: 8,
            decoration: InputDecoration(labelText: 'Description', alignLabelWithHint: true, errorText: _errors['description']),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _highlights,
            decoration: const InputDecoration(labelText: "What's included", helperText: 'Separate with commas: Breakfast, Storytelling'),
          ),
          const SizedBox(height: 12),
          TextField(controller: _duration, decoration: const InputDecoration(labelText: 'How long', hintText: 'Half day, 1 night, 3 hours')),
          const SizedBox(height: 16),
          Text('Kind of experience', style: t.titleSmall),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: _types.entries
                .map((e) => PillTag(label: e.value, selected: e.key == _type, onTap: () => setState(() => _type = e.key)))
                .toList(),
          ),
          const SizedBox(height: 16),
          SmartCard(
            child: Row(children: [
              Expanded(child: Text('Most guests per booking', style: t.titleMedium)),
              IconButton(
                  tooltip: 'Fewer',
                  onPressed: _maxGuests > 1 ? () => setState(() => _maxGuests--) : null,
                  icon: const Icon(Icons.remove_circle_outline_rounded)),
              Text('$_maxGuests', style: t.titleLarge),
              IconButton(
                  tooltip: 'More',
                  onPressed: _maxGuests < 50 ? () => setState(() => _maxGuests++) : null,
                  icon: const Icon(Icons.add_circle_outline_rounded)),
            ]),
          ),
          const SizedBox(height: 12),
          SmartCard(
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Bookable', style: t.titleMedium),
                      Text('Off keeps it as a draft guests can\'t see.', style: t.bodySmall),
                    ],
                  ),
                ),
                Switch(value: _published, activeThumbColor: AppColors.gold, onChanged: (v) => setState(() => _published = v)),
              ],
            ),
          ),
          const SizedBox(height: 24),
          PrimaryButton(label: editing ? 'Save changes' : 'Create listing', loading: _saving, onPressed: _save),
        ],
      ),
    );
  }
}
