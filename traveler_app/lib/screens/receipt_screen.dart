import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:url_launcher/url_launcher.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../services/trip_store.dart';
import '../widgets/common.dart';
import 'payment_method_screen.dart';

/// One booking: what was booked, what was paid and where the money went (as on
/// the website's receipt), with the printable receipt and cancellation.
class ReceiptScreen extends StatefulWidget {
  final Booking booking;
  const ReceiptScreen({super.key, required this.booking});

  @override
  State<ReceiptScreen> createState() => _ReceiptScreenState();
}

class _ReceiptScreenState extends State<ReceiptScreen> {
  late Booking _b = widget.booking;
  bool _busy = false;

  static const _methods = {'ecocash': 'EcoCash', 'onemoney': 'OneMoney', 'innbucks': 'InnBucks', 'card': 'Card'};

  Future<void> _refresh() async {
    try {
      final raw = await ApiService.getBookingRaw(_b.reference, _b.email);
      await TripStore.remember(_b.reference, _b.email, raw);
      if (mounted) setState(() => _b = Booking.fromJson(raw));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _cancel() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Cancel this booking?', style: Theme.of(ctx).textTheme.headlineSmall),
        content: Text(
          _b.isPaid
              ? (_b.refundAmount > 0
                  ? '${_b.refundNote}\n\nUS\$${_b.refundAmount.toStringAsFixed(2)} goes back to the wallet or card that paid.'
                  : _b.refundNote)
              : 'Nothing has been paid, so nothing is refunded.',
          style: Theme.of(ctx).textTheme.bodyLarge,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Keep booking')),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Cancel booking', style: TextStyle(color: AppColors.red)),
          ),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _busy = true);
    try {
      final b = await ApiService.cancelBooking(_b.reference, _b.email);
      if (!mounted) return;
      setState(() => _b = b);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(b.refunded > 0
            ? 'Booking cancelled. Your refund of US\$${b.refunded.toStringAsFixed(2)} is on its way.'
            : 'Booking cancelled.'),
      ));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final b = _b;
    final e = b.experience;
    final t = Theme.of(context).textTheme;
    final (label, bg, fg) = switch (b.status) {
      BookingStatus.confirmed => ('Confirmed', AppColors.msasa100, AppColors.msasa),
      BookingStatus.completed => ('Completed', AppColors.msasa100, AppColors.msasa),
      BookingStatus.cancelled => ('Cancelled', AppColors.red50, AppColors.red),
      BookingStatus.pending => (b.paymentStatus == 'pending' ? 'Payment pending' : 'Not paid', AppColors.gold50, AppColors.gold700),
    };

    return Scaffold(
      backgroundColor: AppColors.mist,
      appBar: AppBar(title: Text(b.isPaid ? 'Receipt' : 'Booking')),
      body: RefreshIndicator(
        color: AppColors.msasa,
        onRefresh: _refresh,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
          children: [
            SmartCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(child: Text(e.title, style: t.titleLarge)),
                      const SizedBox(width: 10),
                      StatusPill(label: label, bg: bg, fg: fg),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text('${e.operatorName} · ${e.location}', style: t.bodySmall),
                  const Padding(padding: EdgeInsets.symmetric(vertical: 14), child: Divider()),
                  _line(context, 'Booking reference', b.reference),
                  _line(context, 'Date', DateFormat('EEEE d MMMM yyyy').format(b.date)),
                  _line(context, 'Guests', '${b.guests}'),
                  if (b.guestName.isNotEmpty) _line(context, 'Booked by', b.guestName),
                  if (b.paymentMethod != null) _line(context, 'Paid with', _methods[b.paymentMethod] ?? b.paymentMethod!),
                  if (b.receiptNumber != null) _line(context, 'Receipt number', b.receiptNumber!),
                  const Padding(padding: EdgeInsets.symmetric(vertical: 14), child: Divider()),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(b.isPaid ? 'Total paid' : 'Total', style: t.titleMedium),
                      PriceTag(amount: b.totalPaid, unit: b.currency, size: 24),
                    ],
                  ),
                  if (b.refunded > 0) ...[
                    const SizedBox(height: 6),
                    Text('Refunded: US\$${b.refunded.toStringAsFixed(2)}',
                        style: t.bodyMedium?.copyWith(color: AppColors.msasa, fontWeight: FontWeight.w700)),
                  ],
                ],
              ),
            ),
            if (b.split.isNotEmpty) ...[
              const SizedBox(height: 18),
              SmartCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Eyebrow('Where your money goes'),
                    const SizedBox(height: 10),
                    for (final line in b.split) _line(context, line.label, 'US\$${line.amount.toStringAsFixed(2)}'),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 20),
            if (b.status == BookingStatus.pending && b.paymentStatus != 'pending' && !b.isPaid) ...[
              PrimaryButton(
                label: 'Pay now',
                onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                  builder: (_) => PaymentMethodScreen(booking: b, email: b.email),
                )),
              ),
              const SizedBox(height: 10),
            ],
            if (b.receiptUrl != null) ...[
              GhostButton(
                label: 'Open printable receipt',
                onPressed: () => launchUrl(Uri.parse(b.receiptUrl!), mode: LaunchMode.externalApplication),
              ),
              const SizedBox(height: 10),
            ],
            if (b.canCancel && b.status != BookingStatus.cancelled) ...[
              TextButton(
                onPressed: _busy ? null : _cancel,
                child: Text(_busy ? 'Cancelling…' : 'Cancel booking',
                    style: const TextStyle(color: AppColors.red, fontWeight: FontWeight.w700)),
              ),
              if (b.isPaid)
                Text(b.refundNote, textAlign: TextAlign.center, style: t.bodySmall),
            ],
          ],
        ),
      ),
    );
  }

  Widget _line(BuildContext context, String label, String value) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(child: Text(label, style: Theme.of(context).textTheme.bodyMedium)),
          const SizedBox(width: 12),
          Flexible(
            child: Text(value,
                textAlign: TextAlign.right,
                style: Theme.of(context).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );
  }
}
