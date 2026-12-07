import 'dart:async';
import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import '../models/experience.dart';
import '../services/api_service.dart';
import '../services/trip_store.dart';
import '../widgets/common.dart';
import 'confirmed_screen.dart';
import 'payment_method_screen.dart';

/// "Waiting for confirmation…": asks the backend every few seconds whether
/// Paynow has confirmed the payment, until it succeeds, fails or times out.
class PaymentProcessingScreen extends StatefulWidget {
  final String reference;
  final String email;
  final bool card;
  final String phoneTail;
  const PaymentProcessingScreen({
    super.key,
    required this.reference,
    required this.email,
    this.card = false,
    this.phoneTail = '',
  });

  @override
  State<PaymentProcessingScreen> createState() => _PaymentProcessingScreenState();
}

enum _Wait { waiting, failed, timedOut }

class _PaymentProcessingScreenState extends State<PaymentProcessingScreen> {
  static const _every = Duration(seconds: 4);
  static const _giveUpAfter = Duration(minutes: 4);
  Timer? _timer;
  late final DateTime _started = DateTime.now();
  _Wait _state = _Wait.waiting;
  bool _checking = false;
  Booking? _last;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(_every, (_) => _check());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _check() async {
    if (_checking || _state != _Wait.waiting) return;
    _checking = true;
    try {
      final raw = await ApiService.getBookingRaw(widget.reference, widget.email);
      final b = Booking.fromJson(raw);
      _last = b;
      await TripStore.remember(widget.reference, widget.email, raw);
      if (!mounted) return;
      if (b.isPaid) {
        _timer?.cancel();
        Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => ConfirmedScreen(booking: b)));
        return;
      }
      if (b.paymentStatus == 'failed' || b.status == BookingStatus.cancelled) {
        _timer?.cancel();
        setState(() => _state = _Wait.failed);
        return;
      }
    } on ApiException {
      // A dropped connection while waiting is normal on mobile data: keep trying.
    } finally {
      _checking = false;
    }
    if (mounted && DateTime.now().difference(_started) > _giveUpAfter) {
      _timer?.cancel();
      setState(() => _state = _Wait.timedOut);
    }
  }

  void _keepWaiting() {
    setState(() => _state = _Wait.waiting);
    _timer = Timer.periodic(_every, (_) => _check());
    _check();
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    final waiting = _state == _Wait.waiting;
    final title = switch (_state) {
      _Wait.waiting => 'Waiting for confirmation…',
      _Wait.failed => "The payment didn't go through",
      _Wait.timedOut => 'Still no answer from your wallet',
    };
    final body = switch (_state) {
      _Wait.waiting => widget.card
          ? 'Finish paying on the Paynow page, then come back here.'
          : 'Approve the prompt on your phone${widget.phoneTail.isEmpty ? '' : ' ending ${widget.phoneTail}'} to finish paying.',
      _Wait.failed => 'Nothing was taken. Go back to try again, or choose another way to pay.',
      _Wait.timedOut =>
        'If you approved it, it may still arrive. Your booking ${widget.reference} is saved under Trips, so you can check later.',
    };
    return PopScope(
      canPop: !waiting,
      child: Scaffold(
        backgroundColor: AppColors.mist,
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              children: [
                const Spacer(),
                Container(
                  width: 84,
                  height: 84,
                  decoration: BoxDecoration(color: waiting ? AppColors.night : AppColors.red50, shape: BoxShape.circle),
                  child: waiting
                      ? const Padding(
                          padding: EdgeInsets.all(22),
                          child: CircularProgressIndicator(strokeWidth: 3, color: AppColors.gold),
                        )
                      : const Icon(Icons.error_outline_rounded, color: AppColors.red, size: 38),
                ),
                const SizedBox(height: 26),
                Text(title, style: t.headlineSmall, textAlign: TextAlign.center),
                const SizedBox(height: 8),
                Text(body, textAlign: TextAlign.center, style: t.bodyMedium),
                const SizedBox(height: 10),
                Text('Booking ${widget.reference}', style: t.bodySmall),
                const Spacer(),
                if (_state == _Wait.timedOut) ...[
                  PrimaryButton(label: 'Keep waiting', onPressed: _keepWaiting),
                  const SizedBox(height: 10),
                ],
                if (_state == _Wait.failed && _last != null && _last!.status == BookingStatus.pending) ...[
                  PrimaryButton(
                    label: 'Try again',
                    onPressed: () => Navigator.of(context).pushReplacement(MaterialPageRoute(
                      builder: (_) => PaymentMethodScreen(booking: _last!, email: widget.email),
                    )),
                  ),
                  const SizedBox(height: 10),
                ],
                if (!waiting)
                  GhostButton(
                    label: 'Back to explore',
                    onPressed: () => Navigator.of(context).popUntil((r) => r.isFirst),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
