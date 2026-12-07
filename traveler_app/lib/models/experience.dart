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
  });

  factory Experience.fromJson(Map<String, dynamic> json) {
    return Experience(
      id: json['id'] as String? ?? '',
      title: json['title'] as String? ?? '',
      location: json['location'] as String? ?? '',
      category: json['category'] as String? ?? 'Wildlife',
      pricePerPerson: (json['pricePerPerson'] as num?)?.toDouble() ?? 0.0,
      rating: (json['rating'] as num?)?.toDouble() ?? 5.0,
      reviewCount: json['reviewCount'] as int? ?? 0,
      operatorName: json['operatorName'] as String? ?? 'Tour Operator',
      description: json['description'] as String? ?? '',
      highlights: (json['highlights'] as List?)?.map((e) => e.toString()).toList() ?? [],
      photo: PlaceholderPhoto.forCategory(json['category'] as String? ?? ''),
      durationHours: json['durationHours'] as int? ?? 2,
      imageUrl: _imageFrom(json),
      crowd: (json['crowd'] ?? json['crowd_level']) is String ? (json['crowd'] ?? json['crowd_level']) as String : null,
    );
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
      };
}

enum BookingStatus { pending, confirmed, completed }

class Booking {
  final String id;
  final Experience experience;
  final DateTime date;
  final int guests;
  final BookingStatus status;
  final double totalPaid;
  final String reference;

  const Booking({
    required this.id,
    required this.experience,
    required this.date,
    required this.guests,
    required this.status,
    required this.totalPaid,
    required this.reference,
  });

  factory Booking.fromJson(Map<String, dynamic> json) {
    return Booking(
      id: json['id'] as String? ?? '',
      experience: Experience.fromJson(json['experience'] as Map<String, dynamic>? ?? {}),
      date: json['date'] != null ? DateTime.tryParse(json['date'] as String) ?? DateTime.now() : DateTime.now(),
      guests: json['guests'] as int? ?? 1,
      status: BookingStatus.values.firstWhere(
        (s) => s.name == json['status'],
        orElse: () => BookingStatus.confirmed,
      ),
      totalPaid: (json['totalPaid'] as num?)?.toDouble() ?? 0.0,
      reference: json['reference'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'experience': experience.toJson(),
        'date': date.toIso8601String(),
        'guests': guests,
        'status': status.name,
        'totalPaid': totalPaid,
        'reference': reference,
      };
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
