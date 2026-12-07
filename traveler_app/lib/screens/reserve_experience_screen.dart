import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../widgets/common.dart';
import 'payment_method_screen.dart';

/// "Who's coming along?" — guest contact details. No account required;
/// this is the only identity information collected, per-booking.
class ReserveExperienceScreen extends StatefulWidget {
  final Experience experience;
  final DateTime date;
  final int guests;
  const ReserveExperienceScreen({super.key, required this.experience, required this.date, required this.guests});

  @override
  State<ReserveExperienceScreen> createState() => _ReserveExperienceScreenState();
}

class _ReserveExperienceScreenState extends State<ReserveExperienceScreen> {
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _country = TextEditingController();
  bool _terms = false;
  bool _saving = false;
  Map<String, String> _fieldErrors = {};

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _phone.dispose();
    _country.dispose();
    super.dispose();
  }

  /// Creates the booking on the backend (held unpaid for a short while), then
  /// moves on to payment.
  Future<void> _continue() async {
    FocusScope.of(context).unfocus();
    setState(() {
      _saving = true;
      _fieldErrors = {};
    });
    try {
      final booking = await ApiService.createBooking(
        experienceId: widget.experience.id,
        date: widget.date,
        guests: widget.guests,
        name: _name.text.trim(),
        email: _email.text.trim(),
        phone: _phone.text.trim(),
        country: _country.text.trim(),
        acceptTerms: _terms,
      );
      if (!mounted) return;
      Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => PaymentMethodScreen(booking: booking, email: _email.text.trim()),
      ));
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _fieldErrors = e.fields);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final total = widget.experience.pricePerPerson * widget.guests;
    return Scaffold(
      backgroundColor: AppColors.cream,
      appBar: AppBar(
        backgroundColor: AppColors.cream,
        elevation: 0,
        title: Text("Who's coming along?", style: Theme.of(context).textTheme.headlineSmall),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new_rounded, color: AppColors.textOnLight, size: 18),
          onPressed: () => Navigator.pop(context),
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
              children: [
                SmartCard(
                  color: AppColors.ink,
                  child: Row(
                    children: [
                      SizedBox(width: 54, height: 54, child: PhotoBlock(photo: widget.experience.photo, height: 54)),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(widget.experience.title,
                                maxLines: 2, overflow: TextOverflow.ellipsis, style: AppTheme.onDarkTextTheme.titleMedium),
                            const SizedBox(height: 4),
                            Text('${DateFormat('EEE, MMM d').format(widget.date)} · ${widget.guests} guest${widget.guests > 1 ? 's' : ''}',
                                style: AppTheme.onDarkTextTheme.bodySmall),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 22),
                Text('Lead guest details', style: Theme.of(context).textTheme.headlineSmall),
                const SizedBox(height: 4),
                Text('Used only for your booking confirmation and reminders.',
                    style: Theme.of(context).textTheme.bodySmall),
                const SizedBox(height: 16),
                TextField(
                  controller: _name,
                  textCapitalization: TextCapitalization.words,
                  autofillHints: const [AutofillHints.name],
                  decoration: InputDecoration(labelText: 'Full name', errorText: _fieldErrors['name']),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  autofillHints: const [AutofillHints.email],
                  decoration: InputDecoration(
                    labelText: 'Email',
                    helperText: 'Your receipt goes here. You need it to find or cancel the booking.',
                    errorText: _fieldErrors['email'],
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _phone,
                  keyboardType: TextInputType.phone,
                  autofillHints: const [AutofillHints.telephoneNumber],
                  decoration: const InputDecoration(labelText: 'Phone number (optional)'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _country,
                  textCapitalization: TextCapitalization.words,
                  decoration: const InputDecoration(labelText: 'Country (optional)'),
                ),
                if (_fieldErrors['date'] != null || _fieldErrors['guests'] != null) ...[
                  const SizedBox(height: 14),
                  Text(_fieldErrors['date'] ?? _fieldErrors['guests']!,
                      style: const TextStyle(fontFamily: AppFonts.body, color: AppColors.red, fontWeight: FontWeight.w600)),
                ],
                const SizedBox(height: 12),
                CheckboxListTile(
                  value: _terms,
                  onChanged: (v) => setState(() => _terms = v ?? false),
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: const Text('I agree to the booking terms and cancellation policy',
                      style: TextStyle(fontFamily: AppFonts.body, fontSize: 14, color: AppColors.inkText)),
                  subtitle: _fieldErrors['acceptTerms'] == null
                      ? const Text('Free cancellation up to 48 hours before your visit.',
                          style: TextStyle(fontFamily: AppFonts.body, fontSize: 12.5))
                      : Text(_fieldErrors['acceptTerms']!,
                          style: const TextStyle(fontFamily: AppFonts.body, fontSize: 12.5, color: AppColors.red)),
                ),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
            decoration: BoxDecoration(
              color: AppColors.card,
              boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.06), blurRadius: 16, offset: const Offset(0, -4))],
            ),
            child: Row(children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Total', style: Theme.of(context).textTheme.bodySmall),
                    Text('\$${total.toStringAsFixed(2)}', style: Theme.of(context).textTheme.titleLarge),
                  ],
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: PrimaryButton(
                  label: 'Continue to payment',
                  loading: _saving,
                  onPressed: _continue,
                ),
              ),
            ]),
          ),
        ],
      ),
    );
  }
}
