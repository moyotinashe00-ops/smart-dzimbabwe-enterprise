import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/experience.dart';
import 'api_service.dart';

/// The guest's bookings, remembered on this phone (there is no guest account).
/// Each entry is a reference plus the email it was booked with, which is all
/// the backend needs to show the booking. The last known state of each booking
/// is kept too, so trips still show without signal.
class TripStore {
  static const _key = 'trips.v1';

  static Future<List<Map<String, dynamic>>> _read() async {
    final prefs = await SharedPreferences.getInstance();
    try {
      final list = jsonDecode(prefs.getString(_key) ?? '[]');
      return (list as List).whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
    } catch (_) {
      return [];
    }
  }

  static Future<void> _write(List<Map<String, dynamic>> entries) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, jsonEncode(entries));
  }

  /// Remember a booking (or refresh what is known about it).
  static Future<void> remember(String reference, String email, [Map<String, dynamic>? snapshot]) async {
    final entries = await _read();
    entries.removeWhere((e) => e['reference'] == reference);
    entries.insert(0, {'reference': reference, 'email': email, if (snapshot != null) 'snapshot': snapshot});
    await _write(entries);
  }

  static Future<void> forget(String reference) async {
    final entries = await _read();
    entries.removeWhere((e) => e['reference'] == reference);
    await _write(entries);
  }

  /// Every remembered booking, refreshed from the backend where it can be
  /// reached; otherwise the last copy saved on the phone.
  static Future<List<Booking>> load() async {
    final entries = await _read();
    final out = <Booking>[];
    for (final e in entries) {
      final ref = '${e['reference']}';
      final email = '${e['email']}';
      try {
        final raw = await ApiService.getBookingRaw(ref, email);
        e['snapshot'] = raw;
        out.add(Booking.fromJson(raw));
      } on ApiException catch (err) {
        if (err.status == 404) continue; // no longer exists
        final snap = e['snapshot'];
        if (snap is Map) out.add(Booking.fromJson(Map<String, dynamic>.from(snap)));
      }
    }
    await _write(entries);
    return out;
  }
}
