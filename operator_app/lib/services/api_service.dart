import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import '../models/models.dart';

/// What went wrong with a request, worded for the person using the app.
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

  /// Set by [login] and [registerOperator]; cleared by [logout].
  static String? authToken;
  static UserRole? role;

  /// The signed-in person's name, for the dashboard greeting.
  static String? userName;

  /// Called when the backend says the session is no longer valid (signed out
  /// elsewhere, or the account was paused), so the app can return to sign-in.
  static void Function()? onSignedOut;

  static Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        if (authToken != null) 'Authorization': 'Token $authToken',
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
    if (res.statusCode == 401 && authToken != null) {
      _clear();
      onSignedOut?.call();
    }
    final fields = <String, String>{};
    if (body['fields'] is Map) (body['fields'] as Map).forEach((k, v) => fields['$k'] = '$v');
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

  static List<Map<String, dynamic>> _results(Map<String, dynamic> body) =>
      (body['results'] as List? ?? []).whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();

  static void _clear() {
    authToken = null;
    role = null;
    userName = null;
  }

  static void _signedIn(Map<String, dynamic> body) {
    authToken = body['token'] as String?;
    role = body['role'] == 'admin' ? UserRole.admin : UserRole.operator;
    final name = body['name'];
    userName = name is String && name.trim().isNotEmpty ? name.trim() : null;
  }

  // --- Auth ---

  /// Signs in with a username (or the account's email) and password. Throws
  /// [ApiException] with a readable message when the details are wrong or the
  /// account can't use [role].
  static Future<void> login(String username, String password, UserRole role) async {
    final body = await _send(http.post(
      _uri('auth/login/'),
      headers: _headers,
      body: jsonEncode({'username': username.trim(), 'password': password, 'role': role.name}),
    ));
    if (body['token'] is! String) throw const ApiException('Sign-in failed. Please try again.');
    _signedIn(body);
  }

  static Future<void> logout() async {
    try {
      if (authToken != null) await _send(http.post(_uri('auth/logout/'), headers: _headers));
    } on ApiException {
      // Signing out on the phone matters more than telling the server.
    } finally {
      _clear();
    }
  }

  /// Creates a host account and signs in to it. Keys: fullName, phone,
  /// location, language (sn/nd/en), username, password, email, payoutMethod,
  /// payoutNumber, acceptTerms.
  static Future<void> registerOperator(Map<String, dynamic> data) async {
    final body = await _send(http.post(_uri('auth/register/'), headers: _headers, body: jsonEncode(data)));
    _signedIn(body);
  }

  // --- Host ---

  static Future<HostSummary> getHostSummary() async =>
      HostSummary.fromJson(await _send(http.get(_uri('host/me/'), headers: _headers)));

  /// Update the host's name, phone, email or payout wallet (only the keys given).
  static Future<HostSummary> updateHostProfile(Map<String, dynamic> changes) async =>
      HostSummary.fromJson(await _send(http.patch(_uri('host/me/'), headers: _headers, body: jsonEncode(changes))));

  /// The signed-in host's listings, or for staff every listing on the platform.
  static Future<List<Listing>> getListings({String? status}) async {
    final path = role == UserRole.admin ? 'staff/listings/' : 'host/listings/';
    final body = await _send(http.get(_uri(path, {if (status != null) 'status': status}), headers: _headers));
    return _results(body).map(Listing.fromJson).toList();
  }

  /// A draft listing written from the host's own description of what they offer.
  static Future<Map<String, dynamic>> draftListing(String text) async {
    final body = await _send(http.post(_uri('host/listings/'), headers: _headers, body: jsonEncode({'text': text})));
    return Map<String, dynamic>.from(body['draft'] as Map? ?? {});
  }

  static Future<Listing> createListing(Listing listing) async => Listing.fromJson(
      await _send(http.post(_uri('host/listings/'), headers: _headers, body: jsonEncode(listing.toEditJson()))));

  static Future<Listing> updateListing(Listing listing) async => Listing.fromJson(await _send(
      http.patch(_uri('host/listings/${listing.id}/'), headers: _headers, body: jsonEncode(listing.toEditJson()))));

  /// Publish or pause a listing.
  static Future<Listing> setListingActive(String id, bool active) async => Listing.fromJson(await _send(
      http.patch(_uri('host/listings/$id/'), headers: _headers, body: jsonEncode({'isActive': active}))));

  /// Deletes a listing; one with bookings is hidden instead. Returns the
  /// backend's message.
  static Future<String> deleteListing(String id) async {
    final body = await _send(http.delete(_uri('host/listings/$id/'), headers: _headers));
    return body['message'] as String? ?? 'Listing deleted.';
  }

  /// Uploads photos (file paths on the phone) to a listing.
  static Future<Listing> uploadListingPhotos(String id, List<String> paths) async {
    final req = http.MultipartRequest('POST', _uri('host/listings/$id/photos/'))
      ..headers.addAll({'Accept': 'application/json', if (authToken != null) 'Authorization': 'Token $authToken'});
    for (final p in paths) {
      req.files.add(await http.MultipartFile.fromPath('photos', p));
    }
    final streamed = await req.send().timeout(const Duration(minutes: 3));
    return Listing.fromJson(_decode(await http.Response.fromStream(streamed)));
  }

  static Future<List<OperatorBooking>> getBookings() async =>
      _results(await _send(http.get(_uri('host/bookings/'), headers: _headers))).map(OperatorBooking.fromJson).toList();

  static Future<void> completeBooking(String id) async =>
      _send(http.post(_uri('host/bookings/$id/complete/'), headers: _headers));

  static Future<HostEarnings> getEarnings() async =>
      HostEarnings.fromJson(await _send(http.get(_uri('host/earnings/'), headers: _headers)));

  static Future<List<SettlementBatch>> getSettlements() async => (await getEarnings()).payouts;

  // --- Platform staff ---

  static Future<StaffOverview> getStaffOverview() async =>
      StaffOverview.fromJson(await _send(http.get(_uri('staff/overview/'), headers: _headers)));

  /// approve, reject, feature or toggle.
  static Future<Listing> listingAction(String id, String action) async => Listing.fromJson(await _send(
      http.post(_uri('staff/listings/$id/action/'), headers: _headers, body: jsonEncode({'action': action}))));

  static Future<List<PlatformOperator>> getOperators() async =>
      _results(await _send(http.get(_uri('staff/operators/'), headers: _headers))).map(PlatformOperator.fromJson).toList();

  /// Pausing a host hides their listings and signs them out.
  static Future<void> togglePauseOperator(String id, bool pause) async => _send(
      http.post(_uri('staff/operators/$id/pause/'), headers: _headers, body: jsonEncode({'pause': pause})));
}
