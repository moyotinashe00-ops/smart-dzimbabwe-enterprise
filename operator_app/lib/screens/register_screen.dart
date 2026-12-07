import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../theme/app_theme.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'operator_home_shell.dart';

/// Host sign-up in three steps, like the website's /onboard/ flow:
/// 1. the account (checked and created on the backend),
/// 2. "say what you offer" in your own words, which the backend turns into a
///    draft listing you can correct,
/// 3. photos, then publish.
class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

enum _Step { account, describe, photos }

class _RegisterScreenState extends State<RegisterScreen> {
  _Step _step = _Step.account;
  bool _busy = false;
  Map<String, String> _errors = {};

  // Step 1
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _location = TextEditingController();
  final _username = TextEditingController();
  final _password = TextEditingController();
  final _email = TextEditingController();
  final _payoutNumber = TextEditingController();
  String _language = 'sn';
  String _wallet = 'ecocash';
  bool _terms = false;
  bool _obscure = true;

  // Step 2
  final _story = TextEditingController();
  final _title = TextEditingController();
  final _price = TextEditingController();
  final _description = TextEditingController();
  List<String> _highlights = [];
  String _serviceType = 'other';
  bool _drafted = false;

  // Step 3
  final List<XFile> _photos = [];

  static const _languages = {'sn': 'chiShona', 'nd': 'isiNdebele', 'en': 'English'};
  static const _wallets = {'ecocash': 'EcoCash', 'onemoney': 'OneMoney', 'innbucks': 'InnBucks'};

  @override
  void dispose() {
    for (final c in [_name, _phone, _location, _username, _password, _email, _payoutNumber, _story, _title, _price, _description]) {
      c.dispose();
    }
    super.dispose();
  }

  void _toast(String msg) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));

  Future<void> _createAccount() async {
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _errors = {};
    });
    try {
      await ApiService.registerOperator({
        'fullName': _name.text.trim(),
        'phone': _phone.text.trim(),
        'location': _location.text.trim(),
        'language': _language,
        'username': _username.text.trim(),
        'password': _password.text,
        'email': _email.text.trim(),
        'payoutMethod': _wallet,
        'payoutNumber': _payoutNumber.text.trim().isEmpty ? _phone.text.trim() : _payoutNumber.text.trim(),
        'acceptTerms': _terms,
      });
      if (mounted) setState(() => _step = _Step.describe);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _errors = e.fields);
      _toast(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _draft() async {
    FocusScope.of(context).unfocus();
    setState(() => _busy = true);
    try {
      final d = await ApiService.draftListing(_story.text.trim());
      if (!mounted) return;
      setState(() {
        _title.text = '${d['title'] ?? ''}';
        _description.text = '${d['description'] ?? ''}';
        _price.text = ((d['price'] as num?) ?? 0).toStringAsFixed(2);
        _highlights = (d['highlights'] as List? ?? []).map((e) => '$e').toList();
        _serviceType = '${d['serviceType'] ?? 'other'}';
        _drafted = true;
      });
    } on ApiException catch (e) {
      if (mounted) _toast(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _publish() async {
    setState(() {
      _busy = true;
      _errors = {};
    });
    try {
      var listing = await ApiService.createListing(Listing(
        id: '',
        title: _title.text.trim(),
        location: '',
        category: '',
        price: double.tryParse(_price.text.trim().replaceAll(',', '.')) ?? 0,
        status: ListingStatus.published,
        bookingsCount: 0,
        rating: 0,
        photo: const PlaceholderPhoto([Color(0xFF2C6B54), Color(0xFF0B2A20)], Icons.storefront_outlined),
        description: _description.text.trim(),
        highlights: _highlights,
        serviceType: _serviceType,
      ));
      if (_photos.isNotEmpty) {
        listing = await ApiService.uploadListingPhotos(listing.id, _photos.map((p) => p.path).toList());
      }
      if (!mounted) return;
      _toast(listing.status == ListingStatus.pending
          ? 'Sent for review. We publish it once the platform team has checked it.'
          : 'Published. Your listing is live and bookable.');
      Navigator.of(context).pushAndRemoveUntil(
        MaterialPageRoute(builder: (_) => const OperatorHomeShell()),
        (route) => false,
      );
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _errors = e.fields;
        if (e.fields.containsKey('title') || e.fields.containsKey('price') || e.fields.containsKey('description')) {
          _step = _Step.describe;
        }
      });
      _toast(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _skipToDashboard() => Navigator.of(context).pushAndRemoveUntil(
        MaterialPageRoute(builder: (_) => const OperatorHomeShell()),
        (route) => false,
      );

  @override
  Widget build(BuildContext context) {
    final steps = ['Account', 'What you offer', 'Photos'];
    return Scaffold(
      backgroundColor: AppColors.night,
      appBar: AppBar(
        leading: IconButton(
          tooltip: 'Back',
          icon: const Icon(Icons.arrow_back_rounded),
          onPressed: () {
            if (_step == _Step.photos) {
              setState(() => _step = _Step.describe);
            } else {
              Navigator.pop(context);
            }
          },
        ),
        title: const Text('Become a host'),
      ),
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 8, 24, 4),
              child: Row(children: [
                for (var i = 0; i < steps.length; i++) ...[
                  _Badge(number: i + 1, label: steps[i], active: _step.index == i, done: _step.index > i),
                  if (i < steps.length - 1) Expanded(child: Container(height: 1, color: AppColors.lineOnDark, margin: const EdgeInsets.symmetric(horizontal: 8))),
                ],
              ]),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(24, 18, 24, 32),
                children: [
                  switch (_step) {
                    _Step.account => _account(),
                    _Step.describe => _describe(),
                    _Step.photos => _photosStep(),
                  },
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _account() {
    final t = AppTheme.onDarkTextTheme;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Your account', style: t.displayMedium),
      const SizedBox(height: 6),
      Text('How guests reach you and where your money goes.', style: t.bodyMedium),
      const SizedBox(height: 20),
      _DarkField(controller: _name, label: 'Your name or business name', error: _errors['fullName'], capitalize: true),
      _DarkField(controller: _phone, label: 'Phone', error: _errors['phone'], keyboard: TextInputType.phone),
      _DarkField(controller: _location, label: 'Where you host guests', hint: 'Great Zimbabwe, Matobo, Binga…', error: _errors['location'], capitalize: true),
      _DarkField(controller: _email, label: 'Email (optional)', error: _errors['email'], keyboard: TextInputType.emailAddress),
      const SizedBox(height: 6),
      Text('Language you prefer', style: t.titleSmall),
      const SizedBox(height: 8),
      Wrap(spacing: 8, children: [
        for (final e in _languages.entries)
          ChoiceChip(
            label: Text(e.value),
            selected: _language == e.key,
            onSelected: (_) => setState(() => _language = e.key),
          ),
      ]),
      const SizedBox(height: 18),
      Text('Payout wallet', style: t.titleSmall),
      const SizedBox(height: 8),
      Wrap(spacing: 8, children: [
        for (final e in _wallets.entries)
          ChoiceChip(
            label: Text(e.value),
            selected: _wallet == e.key,
            onSelected: (_) => setState(() => _wallet = e.key),
          ),
      ]),
      const SizedBox(height: 12),
      _DarkField(
        controller: _payoutNumber,
        label: 'Wallet number (leave empty to use your phone)',
        keyboard: TextInputType.phone,
        error: _errors['payoutNumber'],
      ),
      const SizedBox(height: 6),
      Text('Sign-in details', style: t.titleSmall),
      const SizedBox(height: 10),
      _DarkField(controller: _username, label: 'Username', error: _errors['username']),
      _DarkField(
        controller: _password,
        label: 'Password',
        obscure: _obscure,
        error: _errors['password'],
        suffix: IconButton(
          tooltip: _obscure ? 'Show password' : 'Hide password',
          icon: Icon(_obscure ? Icons.visibility_off_outlined : Icons.visibility_outlined, color: AppColors.textOnDarkMuted),
          onPressed: () => setState(() => _obscure = !_obscure),
        ),
      ),
      CheckboxListTile(
        value: _terms,
        onChanged: (v) => setState(() => _terms = v ?? false),
        contentPadding: EdgeInsets.zero,
        controlAffinity: ListTileControlAffinity.leading,
        side: const BorderSide(color: AppColors.textOnDarkMuted),
        title: Text('I accept the host agreement and privacy policy', style: t.bodyMedium?.copyWith(color: Colors.white)),
        subtitle: _errors['acceptTerms'] == null
            ? null
            : Text(_errors['acceptTerms']!, style: const TextStyle(color: Color(0xFFFF8A8A), fontFamily: AppFonts.body)),
      ),
      const SizedBox(height: 14),
      PrimaryButton(label: 'Create my account', loading: _busy, onPressed: _createAccount),
    ]);
  }

  Widget _describe() {
    final t = AppTheme.onDarkTextTheme;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text("Say what you offer. We'll build the listing.", style: t.displayMedium),
      const SizedBox(height: 6),
      Text('In English, chiShona or isiNdebele: what guests do, where, and the price.', style: t.bodyMedium),
      const SizedBox(height: 16),
      _DarkField(
        controller: _story,
        label: 'Describe your homestay, tour or craft',
        hint: 'I host guests in a thatched rondavel near Great Zimbabwe. \$35 a night with breakfast.',
        lines: 5,
      ),
      PrimaryButton(
        label: _drafted ? 'Write it again' : 'Write my listing',
        icon: Icons.auto_awesome_rounded,
        loading: _busy && !_drafted,
        onPressed: _draft,
      ),
      if (_drafted) ...[
        const SizedBox(height: 24),
        const Eyebrow('Check the draft', onDark: true),
        const SizedBox(height: 10),
        _DarkField(controller: _title, label: 'Title', error: _errors['title']),
        _DarkField(controller: _price, label: 'Price per person (USD)', keyboard: const TextInputType.numberWithOptions(decimal: true), error: _errors['price']),
        _DarkField(controller: _description, label: 'Description', lines: 5, error: _errors['description']),
        if (_highlights.isNotEmpty) ...[
          Text("What's included", style: t.titleSmall),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (final h in _highlights)
              InputChip(label: Text(h), onDeleted: () => setState(() => _highlights.remove(h))),
          ]),
          const SizedBox(height: 16),
        ],
        PrimaryButton(label: 'Next: photos', onPressed: () => setState(() => _step = _Step.photos)),
      ],
      const SizedBox(height: 10),
      TextButton(
        onPressed: _skipToDashboard,
        child: const Text('Do this later', style: TextStyle(color: AppColors.gold, fontWeight: FontWeight.w700)),
      ),
    ]);
  }

  Widget _photosStep() {
    final t = AppTheme.onDarkTextTheme;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Add photos', style: t.displayMedium),
      const SizedBox(height: 6),
      Text('A clear main photo gets far more bookings. The first one becomes the main photo.', style: t.bodyMedium),
      const SizedBox(height: 16),
      Wrap(spacing: 10, runSpacing: 10, children: [
        for (var i = 0; i < _photos.length; i++)
          Stack(children: [
            Container(
              width: 92,
              height: 92,
              decoration: BoxDecoration(color: AppColors.night2, borderRadius: BorderRadius.circular(AppShape.radiusSm)),
              alignment: Alignment.center,
              child: Text(i == 0 ? 'Main' : '${i + 1}', style: t.titleMedium),
            ),
            Positioned(
              right: 0,
              top: 0,
              child: IconButton(
                tooltip: 'Remove',
                icon: const Icon(Icons.close_rounded, size: 18, color: Colors.white),
                onPressed: () => setState(() => _photos.removeAt(i)),
              ),
            ),
          ]),
        InkWell(
          borderRadius: BorderRadius.circular(AppShape.radiusSm),
          onTap: () async {
            final picked = await ImagePicker().pickMultiImage(imageQuality: 85, maxWidth: 2000);
            if (picked.isNotEmpty) setState(() => _photos.addAll(picked));
          },
          child: Container(
            width: 92,
            height: 92,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(AppShape.radiusSm),
              border: Border.all(color: AppColors.gold),
            ),
            child: const Icon(Icons.add_photo_alternate_outlined, color: AppColors.gold),
          ),
        ),
      ]),
      const SizedBox(height: 24),
      PrimaryButton(label: 'Publish my listing', loading: _busy, onPressed: _publish),
    ]);
  }
}

class _Badge extends StatelessWidget {
  final int number;
  final String label;
  final bool active;
  final bool done;
  const _Badge({required this.number, required this.label, required this.active, required this.done});

  @override
  Widget build(BuildContext context) {
    final on = active || done;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Container(
        width: 24,
        height: 24,
        decoration: BoxDecoration(color: on ? AppColors.gold : AppColors.night2, shape: BoxShape.circle),
        alignment: Alignment.center,
        child: done
            ? const Icon(Icons.check_rounded, size: 14, color: AppColors.night)
            : Text('$number',
                style: TextStyle(
                    fontFamily: AppFonts.body, fontWeight: FontWeight.w800, fontSize: 12, color: on ? AppColors.night : AppColors.textOnDarkMuted)),
      ),
      const SizedBox(width: 6),
      Text(label,
          style: TextStyle(
              fontFamily: AppFonts.body, fontSize: 12, fontWeight: FontWeight.w700, color: on ? Colors.white : AppColors.textOnDarkMuted)),
    ]);
  }
}

class _DarkField extends StatelessWidget {
  final TextEditingController controller;
  final String label;
  final String? hint;
  final String? error;
  final TextInputType? keyboard;
  final bool obscure;
  final bool capitalize;
  final int lines;
  final Widget? suffix;
  const _DarkField({
    required this.controller,
    required this.label,
    this.hint,
    this.error,
    this.keyboard,
    this.obscure = false,
    this.capitalize = false,
    this.lines = 1,
    this.suffix,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: TextField(
        controller: controller,
        keyboardType: lines > 1 ? TextInputType.multiline : keyboard,
        obscureText: obscure,
        autocorrect: !obscure,
        minLines: lines,
        maxLines: obscure ? 1 : (lines > 1 ? lines + 3 : 1),
        textCapitalization: capitalize ? TextCapitalization.words : TextCapitalization.sentences,
        style: const TextStyle(color: Colors.white, fontFamily: AppFonts.body),
        decoration: InputDecoration(
          labelText: label,
          hintText: hint,
          errorText: error,
          alignLabelWithHint: lines > 1,
          suffixIcon: suffix,
          filled: true,
          fillColor: AppColors.night2,
          labelStyle: const TextStyle(color: AppColors.textOnDarkMuted, fontFamily: AppFonts.body),
          hintStyle: TextStyle(color: AppColors.textOnDarkMuted.withValues(alpha: 0.7), fontFamily: AppFonts.body),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(AppShape.radiusSm),
            borderSide: const BorderSide(color: AppColors.lineOnDark),
          ),
        ),
      ),
    );
  }
}
