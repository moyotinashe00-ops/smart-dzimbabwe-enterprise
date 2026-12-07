import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../services/trip_store.dart';
import '../widgets/common.dart';
import 'payment_processing_screen.dart';

enum _PayOption { ecocash, onemoney, innbucks, card }

/// "How would you like to pay?" — mobile money (EcoCash / OneMoney / Innbucks)
/// with phone number input, and card as the fallback.
class PaymentMethodScreen extends StatefulWidget {
  /// The booking just created on the backend (unpaid, held for a while).
  final Booking booking;
  final String email;
  const PaymentMethodScreen({super.key, required this.booking, required this.email});

  @override
  State<PaymentMethodScreen> createState() => _PaymentMethodScreenState();
}

class _PaymentMethodScreenState extends State<PaymentMethodScreen> {
  _PayOption _option = _PayOption.ecocash;
  final _phoneController = TextEditingController();
  bool _starting = false;
  String? _phoneError;

  /// Asks the backend to start the payment: a prompt on the phone for mobile
  /// money, or Paynow's card page in the browser. Then waits for the result.
  Future<void> _pay() async {
    FocusScope.of(context).unfocus();
    setState(() {
      _starting = true;
      _phoneError = null;
    });
    final b = widget.booking;
    try {
      final r = await ApiService.payBooking(
        reference: b.reference,
        email: widget.email,
        method: _option.name,
        phone: _phoneController.text.trim(),
      );
      await TripStore.remember(b.reference, widget.email);
      if (r.redirectUrl != null) {
        await launchUrl(Uri.parse(r.redirectUrl!), mode: LaunchMode.externalApplication);
      }
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(
        builder: (_) => PaymentProcessingScreen(
          reference: b.reference,
          email: widget.email,
          card: _option == _PayOption.card,
          phoneTail: _phoneController.text.trim().length >= 4
              ? _phoneController.text.trim().substring(_phoneController.text.trim().length - 4)
              : '',
        ),
      ));
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _phoneError = e.fields['phone']);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  @override
  void dispose() {
    _phoneController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final total = widget.booking.totalPaid;
    final showPhoneInput = _option == _PayOption.ecocash || _option == _PayOption.onemoney || _option == _PayOption.innbucks;

    return Scaffold(
      backgroundColor: AppColors.cream,
      appBar: AppBar(
        backgroundColor: AppColors.cream,
        elevation: 0,
        title: Text('How would you like to pay?', style: Theme.of(context).textTheme.headlineSmall),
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
                Text('Mobile money & instant wallets', style: Theme.of(context).textTheme.titleSmall),
                const SizedBox(height: 10),
                _PayTile(
                  title: 'EcoCash',
                  subtitle: 'Pay instantly via EcoCash prompt',
                  fallbackIcon: Icons.smartphone_rounded,
                  assetIconPath: 'assets/images/payicons/ecocash.png',
                  selected: _option == _PayOption.ecocash,
                  onTap: () => setState(() => _option = _PayOption.ecocash),
                ),
                const SizedBox(height: 10),
                _PayTile(
                  title: 'OneMoney',
                  subtitle: 'Pay instantly via OneMoney prompt',
                  fallbackIcon: Icons.account_balance_wallet_rounded,
                  assetIconPath: 'assets/images/payicons/onemoney.png',
                  selected: _option == _PayOption.onemoney,
                  onTap: () => setState(() => _option = _PayOption.onemoney),
                ),
                const SizedBox(height: 10),
                _PayTile(
                  title: 'Innbucks',
                  subtitle: 'Pay via Innbucks instant transfer',
                  fallbackIcon: Icons.bolt_rounded,
                  assetIconPath: 'assets/images/payicons/innbucks.png',
                  selected: _option == _PayOption.innbucks,
                  onTap: () => setState(() => _option = _PayOption.innbucks),
                ),
                const SizedBox(height: 16),
                if (showPhoneInput) ...[
                  TextField(
                    controller: _phoneController,
                    keyboardType: TextInputType.phone,
                    style: const TextStyle(fontFamily: 'HankenGrotesk'),
                    decoration: InputDecoration(
                      labelText: 'Number that will approve the payment',
                      hintText: 'e.g. 077 123 4567',
                      errorText: _phoneError,
                      prefixIcon: const Icon(Icons.phone_iphone_rounded, color: AppColors.goldDeep, size: 20),
                      filled: true,
                      fillColor: AppColors.card,
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: AppColors.line)),
                      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: AppColors.line)),
                      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: AppColors.gold, width: 1.6)),
                      labelStyle: const TextStyle(fontFamily: 'HankenGrotesk', color: AppColors.textOnLightMuted),
                      hintStyle: const TextStyle(fontFamily: 'HankenGrotesk', color: AppColors.textOnLightMuted),
                    ),
                  ),
                  const SizedBox(height: 20),
                ],
                Text('Card', style: Theme.of(context).textTheme.titleSmall),
                const SizedBox(height: 10),
                _PayTile(
                  title: 'Visa / Mastercard',
                  subtitle: 'International & local cards accepted',
                  fallbackIcon: Icons.credit_card_rounded,
                  assetIconPath: 'assets/images/payicons/visa.png',
                  selected: _option == _PayOption.card,
                  onTap: () => setState(() => _option = _PayOption.card),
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
                    Text('Total due', style: Theme.of(context).textTheme.bodySmall),
                    Text('\$${total.toStringAsFixed(2)}', style: Theme.of(context).textTheme.titleLarge),
                  ],
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: PrimaryButton(
                  label: 'Confirm & pay',
                  loading: _starting,
                  onPressed: _pay,
                ),
              ),
            ]),
          ),
        ],
      ),
    );
  }
}

class _PayTile extends StatelessWidget {
  final String title;
  final String subtitle;
  final IconData fallbackIcon;
  final String? assetIconPath;
  final bool selected;
  final VoidCallback onTap;
  const _PayTile({
    required this.title,
    required this.subtitle,
    required this.fallbackIcon,
    this.assetIconPath,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return SmartCard(
      onTap: onTap,
      color: selected ? AppColors.ink : AppColors.card,
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(
              color: selected ? AppColors.gold.withValues(alpha: 0.18) : AppColors.cream,
              shape: BoxShape.circle,
            ),
            child: assetIconPath != null
                ? Image.asset(
                    assetIconPath!,
                    fit: BoxFit.contain,
                    errorBuilder: (_, __, ___) => Icon(fallbackIcon, color: selected ? AppColors.gold : AppColors.textOnLight, size: 20),
                  )
                : Icon(fallbackIcon, color: selected ? AppColors.gold : AppColors.textOnLight, size: 20),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: (selected ? AppTheme.onDarkTextTheme : Theme.of(context).textTheme).titleMedium),
                Text(subtitle, style: (selected ? AppTheme.onDarkTextTheme : Theme.of(context).textTheme).bodySmall),
              ],
            ),
          ),
          Icon(selected ? Icons.radio_button_checked_rounded : Icons.radio_button_off_rounded,
              color: selected ? AppColors.gold : AppColors.textOnLightMuted),
        ],
      ),
    );
  }
}
