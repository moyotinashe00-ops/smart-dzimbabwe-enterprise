import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import '../models/experience.dart';

/// What went wrong with a request, worded for the guest.
class ApiException implements Exception {
  final String message;
  final Map<String, String> fields;
  final int? status;
  const ApiException(this.message, {this.fields = const {}, this.status});

  @override
  String toString() => message;
}

/// The Smart Dzimbabwe backend's app API (`/api/mobile/v1/` on the Django
/// site). Build with `--dart-define=API_URL=https://your-host/api/mobile/v1`
/// to point the app at another server.
class ApiService {
  static String baseUrl = const String.fromEnvironment(
    'API_URL',
    defaultValue: 'https://smart-dzimbabwe-enterprise.up.railway.app/api/mobile/v1',
  );

  static const _timeout = Duration(seconds: 25);

  static Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      };

  static Uri _uri(String path, [Map<String, String>? query]) {
    final base = baseUrl.endsWith('/') ? baseUrl : '$baseUrl/';
    return Uri.parse('$base$path').replace(queryParameters: (query == null || query.isEmpty) ? null : query);
  }

  static Map<String, dynamic> _decode(http.Response res) {
    Map<String, dynamic> body = {};
    try {
      final parsed = jsonDecode(utf8.decode(res.bodyBytes));
      if (parsed is Map<String, dynamic>) body = parsed;
    } catch (_) {}
    if (res.statusCode >= 200 && res.statusCode < 300) return body;
    final fields = <String, String>{};
    if (body['fields'] is Map) {
      (body['fields'] as Map).forEach((k, v) => fields['$k'] = '$v');
    }
    throw ApiException(
      body['error'] as String? ?? body['detail'] as String? ?? 'The server had a problem (${res.statusCode}). Please try again.',
      fields: fields,
      status: res.statusCode,
    );
  }

  static Future<Map<String, dynamic>> _send(Future<http.Response> request) async {
    try {
      return _decode(await request.timeout(_timeout));
    } on ApiException {
      rethrow;
    } on TimeoutException {
      throw const ApiException('The connection is slow. Check your signal and try again.');
    } catch (_) {
      throw const ApiException("Couldn't reach Smart Dzimbabwe. Check your connection and try again.");
    }
  }

  // --- Experiences ---

  /// [category] is a service type from the backend (homestay, guide, artisan,
  /// experience) or 'All'.
  static Future<List<Experience>> getExperiences({String? category, String? query}) async {
    try {
      final body = await _send(http.get(
        _uri('experiences/', {
          if (category != null && category != 'All') 'type': category,
          if (query != null && query.isNotEmpty) 'q': query,
        }),
        headers: _headers,
      ));
      return (body['results'] as List? ?? [])
          .whereType<Map>()
          .map((e) => Experience.fromJson(Map<String, dynamic>.from(e)))
          .toList();
    } on ApiException {
      return [];
    }
  }

  static Future<Experience?> getExperienceById(String id) async {
    try {
      return Experience.fromJson(await _send(http.get(_uri('experiences/$id/'), headers: _headers)));
    } on ApiException {
      return null;
    }
  }

  // --- Bookings (guests have no account: reference + email reach a booking) ---

  static Future<Booking> createBooking({
    required String experienceId,
    required DateTime date,
    required int guests,
    required String name,
    required String email,
    String phone = '',
    String country = '',
    required bool acceptTerms,
  }) async {
    final d = '${date.year.toString().padLeft(4, '0')}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';
    return Booking.fromJson(await _send(http.post(
      _uri('bookings/'),
      headers: _headers,
      body: jsonEncode({
        'experienceId': experienceId,
        'date': d,
        'guests': guests,
        'name': name,
        'email': email,
        'phone': phone,
        'country': country,
        'acceptTerms': acceptTerms,
      }),
    )));
  }

  static Future<Booking> getBooking(String reference, String email) async =>
      Booking.fromJson(await getBookingRaw(reference, email));

  /// The booking as the backend sends it (kept on the phone by TripStore).
  static Future<Map<String, dynamic>> getBookingRaw(String reference, String email) =>
      _send(http.get(_uri('bookings/$reference/', {'email': email}), headers: _headers));

  /// Starts the payment. [method] is ecocash, onemoney, innbucks or card.
  /// Returns the booking and, for card, the Paynow page to open (if any).
  static Future<({Booking booking, String? redirectUrl, String instructions})> payBooking({
    required String reference,
    required String email,
    required String method,
    String phone = '',
  }) async {
    final body = await _send(http.post(
      _uri('bookings/$reference/pay/'),
      headers: _headers,
      body: jsonEncode({'email': email, 'method': method, 'phone': phone}),
    ));
    return (
      booking: Booking.fromJson(body),
      redirectUrl: body['redirectUrl'] as String?,
      instructions: body['instructions'] as String? ?? '',
    );
  }

  static Future<Booking> cancelBooking(String reference, String email, {String reason = ''}) async {
    return Booking.fromJson(await _send(http.post(
      _uri('bookings/$reference/cancel/'),
      headers: _headers,
      body: jsonEncode({'email': email, 'reason': reason}),
    )));
  }

  /// A verified review of a paid booking. Returns the backend's message.
  static Future<String> reviewBooking(String reference, String email, {required int rating, required String text}) async {
    final body = await _send(http.post(
      _uri('bookings/$reference/review/'),
      headers: _headers,
      body: jsonEncode({'email': email, 'rating': rating, 'text': text}),
    ));
    return body['message'] as String? ?? 'Thanks for your review.';
  }

  // --- Notifications ---
  // The backend sends booking updates by email and SMS; the app has no feed yet.
  static Future<List<AppNotification>> getNotifications() async => [];
}
