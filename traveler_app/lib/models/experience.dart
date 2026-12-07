import 'package:flutter/material.dart';

class PlaceholderPhoto {
  final List<Color> gradient;
  final IconData icon;
  const PlaceholderPhoto(this.gradient, this.icon);

  Map<String, dynamic> toJson() => {'icon': icon.codePoint};

  factory PlaceholderPhoto.fromJson(Map<String, dynamic> json) => const PlaceholderPhoto(
        [Color(0xFF2C6B54), Color(0xFF0B2A20)],
        Icons.explore_outlined,
      );

  /// The website tints its placeholders by kind of place: water blue,
  /// bush green or ochre stone, each with the category's icon.
  factory PlaceholderPhoto.forCategory(String category) {
    final c = category.toLowerCase();
    const water = [Color(0xFF2F6276), Color(0xFF0E2E37)];
    const bush = [Color(0xFF2C6B54), Color(0xFF0B2A20)];
    const stone = [Color(0xFF94681A), Color(0xFF33240A)];
    if (c.contains('water') || c.contains('fall')) return const PlaceholderPhoto(water, Icons.water_outlined);
    if (c.contains('wild') || c.contains('safari')) return const PlaceholderPhoto(bush, Icons.forest_outlined);
    if (c.contains('heritage') || c.contains('history')) return const PlaceholderPhoto(stone, Icons.account_balance_outlined);
    if (c.contains('adventure') || c.contains('guide') || c.contains('tour')) return const PlaceholderPhoto(stone, Icons.signpost_outlined);
    if (c.contains('culture') || c.contains('craft') || c.contains('artisan')) return const PlaceholderPhoto(water, Icons.palette_outlined);
    if (c.contains('home') || c.contains('stay') || c.contains('accommodation')) return const PlaceholderPhoto(stone, Icons.cottage_outlined);
    return const PlaceholderPhoto(bush, Icons.place_outlined);
  }
}

class Experience {
  final String id;
  final String title;
  final String location;
  final String category;
  final double pricePerPerson;
  final double rating;
  final int reviewCount;
  final String operatorName;
  final String description;
  final List<String> highlights;
  final PlaceholderPhoto photo;
  final int durationHours;
  /// A real photo, when the backend sends one (`imageUrl`, `image` or `photo_url`).
  final String? imageUrl;
  /// How busy the place is right now, when the backend says
  /// (`crowd`: quiet, steady, busy or saturated), as on the website's cards.
  final String? crowd;
  /// The host's own wording for how long it lasts ("Half day", "1 night").
  final String duration;
  final int maxGuests;
  final String currency;
  final List<String> photos;
  /// Share of the price that reaches the host (detail only).
  final int? hostSharePercent;
  /// Dates the host has blocked (detail only), as [start, end] pairs.
  final List<DateTimeRange> blockedDates;

  const Experience({
    required this.id,
    required this.title,
    required this.location,
    required this.category,
    required this.pricePerPerson,
    required this.rating,
    required this.reviewCount,
    required this.operatorName,
    required this.description,
    required this.highlights,
    required this.photo,
    required this.durationHours,
    this.imageUrl,
    this.crowd,
    this.duration = '',
    this.maxGuests = 8,
    this.currency = 'USD',
    this.photos = const [],
    this.hostSharePercent,
    this.blockedDates = const [],
  });

  /// True when the host has blocked [day].
  bool isBlocked(DateTime day) {
    final d = DateTime(day.year, day.month, day.day);
    return blockedDates.any((r) => !d.isBefore(r.start) && !d.isAfter(r.end));
  }

  factory Experience.fromJson(Map<String, dynamic> json) {
    return Experience(
      id: json['id']?.toString() ?? '',
      title: json['title'] as String? ?? '',
      location: json['location'] as String? ?? '',
      category: json['category'] as String? ?? 'Experience',
      pricePerPerson: (json['pricePerPerson'] as num?)?.toDouble() ?? 0.0,
      rating: (json['rating'] as num?)?.toDouble() ?? 0.0,
      reviewCount: json['reviewCount'] as int? ?? 0,
      operatorName: json['operatorName'] as String? ?? 'Tour Operator',
      description: json['description'] as String? ?? '',
      highlights: (json['highlights'] as List?)?.map((e) => e.toString()).toList() ?? [],
      photo: PlaceholderPhoto.forCategory(json['category'] as String? ?? ''),
      durationHours: json['durationHours'] as int? ?? 2,
      imageUrl: _imageFrom(json),
      crowd: (json['crowd'] ?? json['crowd_level']) is String ? (json['crowd'] ?? json['crowd_level']) as String : null,
      duration: json['duration'] as String? ?? '',
      maxGuests: (json['maxGuests'] as num?)?.toInt() ?? 8,
      currency: json['currency'] as String? ?? 'USD',
      photos: (json['photos'] as List?)?.whereType<String>().toList() ?? const [],
      hostSharePercent: (json['hostSharePercent'] as num?)?.toInt(),
      blockedDates: (json['blockedDates'] as List?)
              ?.whereType<Map>()
              .map((m) {
                final a = DateTime.tryParse('${m['start']}');
                final b = DateTime.tryParse('${m['end']}');
                return a == null || b == null ? null : DateTimeRange(start: a, end: b);
              })
              .whereType<DateTimeRange>()
              .toList() ??
          const [],
    );
  }

  /// The duration as guests read it: the host's words, else a rough label.
  String get durationLabel {
    if (duration.isNotEmpty) return duration;
    final h = durationHours;
    if (h >= 20) return '${(h / 24).round()} night${h >= 36 ? 's' : ''}';
    if (h >= 7) return 'Full day';
    if (h >= 4) return 'Half day';
    return '$h hour${h == 1 ? '' : 's'}';
  }

  static String? _imageFrom(Map<String, dynamic> json) {
    final v = json['imageUrl'] ?? json['image'] ?? json['photo_url'];
    return v is String && v.isNotEmpty ? v : null;
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'title': title,
        'location': location,
        'category': category,
        'pricePerPerson': pricePerPerson,
        'rating': rating,
        'reviewCount': reviewCount,
        'operatorName': operatorName,
        'description': description,
        'highlights': highlights,
        'photo': photo.toJson(),
        'durationHours': durationHours,
        if (imageUrl != null) 'imageUrl': imageUrl,
        if (crowd != null) 'crowd': crowd,
        'duration': duration,
        'maxGuests': maxGuests,
        'currency': currency,
        'photos': photos,
      };
}

enum BookingStatus { pending, confirmed, completed, cancelled }

/// One line of the money split on a paid booking ("Paid to your host"…).
class SplitLine {
  final String label;
  final String party;
  final double amount;
  const SplitLine(this.label, this.party, this.amount);
}

/// A guest's booking as the backend reports it. Guests have no account: the
/// app keeps each booking's reference and email on the phone and asks the
/// backend for the latest state with both.
class Booking {
  final String id;
  final String reference;
  final String email;
  final String guestName;
  final Experience experience;
  final DateTime date;
  final int guests;
  final BookingStatus status;
  final double totalPaid;
  final String currency;
  /// pending, success, failed, refunded or partially_refunded; null before paying.
  final String? paymentStatus;
  final String? paymentMethod;
  final String? receiptNumber;
  final String? receiptUrl;
  final List<SplitLine> split;
  final bool canCancel;
  final int refundPercent;
  final double refundAmount;
  final String refundNote;
  final double refunded;

  const Booking({
    required this.id,
    required this.reference,
    required this.experience,
    required this.date,
    required this.guests,
    required this.status,
    required this.totalPaid,
    this.email = '',
    this.guestName = '',
    this.currency = 'USD',
    this.paymentStatus,
    this.paymentMethod,
    this.receiptNumber,
    this.receiptUrl,
    this.split = const [],
    this.canCancel = false,
    this.refundPercent = 0,
    this.refundAmount = 0,
    this.refundNote = '',
    this.refunded = 0,
  });

  bool get isPaid => paymentStatus == 'success' || paymentStatus == 'partially_refunded' || paymentStatus == 'refunded';

  factory Booking.fromJson(Map<String, dynamic> json) {
    final payment = json['payment'] is Map ? Map<String, dynamic>.from(json['payment'] as Map) : null;
    return Booking(
      id: json['id']?.toString() ?? '',
      reference: json['reference'] as String? ?? '',
      email: json['email'] as String? ?? '',
      guestName: json['guestName'] as String? ?? '',
      experience: Experience.fromJson(json['experience'] is Map ? Map<String, dynamic>.from(json['experience'] as Map) : {}),
      date: DateTime.tryParse('${json['date']}') ?? DateTime.now(),
      guests: (json['guests'] as num?)?.toInt() ?? 1,
      status: BookingStatus.values.firstWhere((s) => s.name == json['status'], orElse: () => BookingStatus.pending),
      totalPaid: (json['totalPaid'] as num?)?.toDouble() ?? 0.0,
      currency: json['currency'] as String? ?? 'USD',
      paymentStatus: payment?['status'] as String?,
      paymentMethod: payment?['method'] as String?,
      receiptNumber: payment?['receiptNumber'] as String?,
      receiptUrl: json['receiptUrl'] as String?,
      split: (json['split'] as List?)
              ?.whereType<Map>()
              .map((m) => SplitLine('${m['label']}', '${m['party']}', (m['amount'] as num?)?.toDouble() ?? 0))
              .toList() ??
          const [],
      canCancel: json['canCancel'] as bool? ?? false,
      refundPercent: (json['refundPercent'] as num?)?.toInt() ?? 0,
      refundAmount: (json['refundAmount'] as num?)?.toDouble() ?? 0,
      refundNote: json['refundNote'] as String? ?? '',
      refunded: (json['refunds'] as List?)
              ?.whereType<Map>()
              .fold<double>(0, (sum, r) => sum + ((r['amount'] as num?)?.toDouble() ?? 0)) ??
          0,
    );
  }
}

class AppNotification {
  final String title;
  final String body;
  final String time;
  final IconData icon;
  final bool unread;

  const AppNotification({
    required this.title,
    required this.body,
    required this.time,
    required this.icon,
    this.unread = false,
  });

  factory AppNotification.fromJson(Map<String, dynamic> json) {
    return AppNotification(
      title: json['title'] as String? ?? '',
      body: json['body'] as String? ?? '',
      time: json['time'] as String? ?? '',
      icon: Icons.notifications_active_rounded,
      unread: json['unread'] as bool? ?? false,
    );
  }

  Map<String, dynamic> toJson() => {
        'title': title,
        'body': body,
        'time': time,
        'unread': unread,
      };
}
