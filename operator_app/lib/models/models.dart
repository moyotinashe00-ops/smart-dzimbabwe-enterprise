import 'package:flutter/material.dart';

enum UserRole { operator, admin }

class PlaceholderPhoto {
  final List<Color> gradient;
  final IconData icon;
  const PlaceholderPhoto(this.gradient, this.icon);

  Map<String, dynamic> toJson() => {
        'icon': icon.codePoint,
      };

  factory PlaceholderPhoto.fromJson(Map<String, dynamic> json) => const PlaceholderPhoto(
        [Color(0xFF1C4A63), Color(0xFF0E2A1E)],
        Icons.photo_library_rounded,
      );
}

class ServiceMedia {
  final String id;
  final String type; // 'image' or 'video'
  final String path;
  final String? thumbnailPath;

  ServiceMedia({
    required this.id,
    required this.type,
    required this.path,
    this.thumbnailPath,
  });

  factory ServiceMedia.fromJson(Map<String, dynamic> json) {
    return ServiceMedia(
      id: json['id'] as String? ?? '',
      type: json['type'] as String? ?? 'image',
      path: json['path'] as String? ?? '',
      thumbnailPath: json['thumbnailPath'] as String?,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'type': type,
        'path': path,
        'thumbnailPath': thumbnailPath,
      };
}

enum ListingStatus { published, draft, pending }

class Listing {
  final String id;
  final String title;
  final String location;
  final String category;
  final double price;
  final ListingStatus status;
  final int bookingsCount;
  final double rating;
  final PlaceholderPhoto photo;
  final String description;
  final List<String> highlights;
  final String duration;
  final int maxGuests;
  final String serviceType;
  final String? imageUrl;
  final List<String> photos;
  final String operatorName;
  final bool featured;
  final int reviewCount;

  const Listing({
    required this.id,
    required this.title,
    required this.location,
    required this.category,
    required this.price,
    required this.status,
    required this.bookingsCount,
    required this.rating,
    required this.photo,
    this.description = '',
    this.highlights = const [],
    this.duration = '',
    this.maxGuests = 8,
    this.serviceType = 'other',
    this.imageUrl,
    this.photos = const [],
    this.operatorName = '',
    this.featured = false,
    this.reviewCount = 0,
  });

  /// The fields the backend accepts when creating or editing a listing.
  Map<String, dynamic> toEditJson() => {
        'title': title,
        'description': description,
        'price': price.toStringAsFixed(2),
        'serviceType': serviceType,
        'highlights': highlights,
        'duration': duration,
        'maxGuests': maxGuests,
      };

  factory Listing.fromJson(Map<String, dynamic> json) {
    return Listing(
      id: json['id']?.toString() ?? '',
      title: json['title'] as String? ?? '',
      location: json['location'] as String? ?? '',
      category: json['category'] as String? ?? 'Experience',
      price: (json['price'] as num?)?.toDouble() ?? 0.0,
      status: ListingStatus.values.firstWhere(
        (s) => s.name == json['status'],
        orElse: () => ListingStatus.published,
      ),
      bookingsCount: (json['bookingsCount'] as num?)?.toInt() ?? 0,
      rating: (json['rating'] as num?)?.toDouble() ?? 0.0,
      photo: const PlaceholderPhoto([Color(0xFF2C6B54), Color(0xFF0B2A20)], Icons.storefront_outlined),
      description: json['description'] as String? ?? '',
      highlights: (json['highlights'] as List?)?.map((e) => '$e').toList() ?? const [],
      duration: json['duration'] as String? ?? '',
      maxGuests: (json['maxGuests'] as num?)?.toInt() ?? 8,
      serviceType: json['serviceType'] as String? ?? 'other',
      imageUrl: json['imageUrl'] as String?,
      photos: (json['photos'] as List?)?.whereType<String>().toList() ?? const [],
      operatorName: json['operatorName'] as String? ?? '',
      featured: json['featured'] as bool? ?? false,
      reviewCount: (json['reviewCount'] as num?)?.toInt() ?? 0,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'title': title,
        'location': location,
        'category': category,
        'price': price,
        'status': status.name,
        'bookingsCount': bookingsCount,
        'rating': rating,
        'photo': photo.toJson(),
      };
}

enum BookingStatus { pending, confirmed, completed, cancelled }

class OperatorBooking {
  final String id;
  final String listingTitle;
  final String guestName;
  final DateTime date;
  final int guests;
  final double amount;
  final BookingStatus status;

  const OperatorBooking({
    required this.id,
    required this.listingTitle,
    required this.guestName,
    required this.date,
    required this.guests,
    required this.amount,
    required this.status,
  });

  factory OperatorBooking.fromJson(Map<String, dynamic> json) {
    return OperatorBooking(
      id: json['id']?.toString() ?? '',
      listingTitle: json['listingTitle'] as String? ?? '',
      guestName: json['guestName'] as String? ?? '',
      date: json['date'] != null ? DateTime.tryParse(json['date'] as String) ?? DateTime.now() : DateTime.now(),
      guests: json['guests'] as int? ?? 1,
      amount: (json['amount'] as num?)?.toDouble() ?? 0.0,
      status: BookingStatus.values.firstWhere(
        (s) => s.name == json['status'],
        orElse: () => BookingStatus.confirmed,
      ),
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'listingTitle': listingTitle,
        'guestName': guestName,
        'date': date.toIso8601String(),
        'guests': guests,
        'amount': amount,
        'status': status.name,
      };
}

class SettlementBatch {
  final String id;
  final DateTime date;
  final double amount;
  final String status;
  final int bookingsCount;
  final String listingTitle;

  const SettlementBatch({
    required this.id,
    required this.date,
    required this.amount,
    required this.status,
    required this.bookingsCount,
    this.listingTitle = '',
  });

  factory SettlementBatch.fromJson(Map<String, dynamic> json) {
    return SettlementBatch(
      id: json['id']?.toString() ?? '',
      date: json['date'] != null ? DateTime.tryParse(json['date'] as String) ?? DateTime.now() : DateTime.now(),
      amount: (json['amount'] as num?)?.toDouble() ?? 0.0,
      status: json['status'] as String? ?? 'Paid out',
      bookingsCount: (json['bookingsCount'] as num?)?.toInt() ?? 0,
      listingTitle: json['listingTitle'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'date': date.toIso8601String(),
        'amount': amount,
        'status': status,
        'bookingsCount': bookingsCount,
      };
}

class PendingApproval {
  final String title;
  final String subtitle;
  final IconData icon;
  /// 'listing' or 'host'.
  final String kind;
  final String id;
  const PendingApproval({required this.title, required this.subtitle, required this.icon, this.kind = '', this.id = ''});

  factory PendingApproval.fromJson(Map<String, dynamic> json) {
    final kind = json['kind'] as String? ?? '';
    return PendingApproval(
      title: json['title'] as String? ?? '',
      subtitle: json['subtitle'] as String? ?? '',
      icon: kind == 'host' ? Icons.badge_outlined : Icons.storefront_outlined,
      kind: kind,
      id: json['id']?.toString() ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
        'title': title,
        'subtitle': subtitle,
      };
}

class PlatformOperator {
  final String id;
  final String businessName;
  final String ownerName;
  final String email;
  bool isPaused;
  final int listingsCount;

  PlatformOperator({
    required this.id,
    required this.businessName,
    required this.ownerName,
    required this.email,
    this.isPaused = false,
    required this.listingsCount,
  });

  factory PlatformOperator.fromJson(Map<String, dynamic> json) {
    return PlatformOperator(
      id: json['id']?.toString() ?? '',
      businessName: json['businessName'] as String? ?? '',
      ownerName: json['ownerName'] as String? ?? '',
      email: json['email'] as String? ?? '',
      isPaused: json['isPaused'] as bool? ?? false,
      listingsCount: json['listingsCount'] as int? ?? 0,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'businessName': businessName,
        'ownerName': ownerName,
        'email': email,
        'isPaused': isPaused,
        'listingsCount': listingsCount,
      };
}


/// The signed-in host's figures for the dashboard (from /host/me/).
class HostSummary {
  final String name;
  final String location;
  final bool verified;
  final double paidOut;
  final double awaiting;
  final double earnedThisMonth;
  final int upcomingVisits;
  final int pendingBookings;
  final String? crowd;
  final int? crowdPercent;
  final double keepPer100;
  final String payoutMethod;
  final String payoutNumber;
  final String phone;
  final String email;

  const HostSummary({
    required this.name,
    this.location = '',
    this.verified = false,
    this.paidOut = 0,
    this.awaiting = 0,
    this.earnedThisMonth = 0,
    this.upcomingVisits = 0,
    this.pendingBookings = 0,
    this.crowd,
    this.crowdPercent,
    this.keepPer100 = 0,
    this.payoutMethod = '',
    this.payoutNumber = '',
    this.phone = '',
    this.email = '',
  });

  factory HostSummary.fromJson(Map<String, dynamic> j) {
    double d(String k) => (j[k] as num?)?.toDouble() ?? 0;
    return HostSummary(
      name: j['name'] as String? ?? '',
      location: j['location'] as String? ?? '',
      verified: j['verified'] as bool? ?? false,
      paidOut: d('paidOut'),
      awaiting: d('awaiting'),
      earnedThisMonth: d('earnedThisMonth'),
      upcomingVisits: (j['upcomingVisits'] as num?)?.toInt() ?? 0,
      pendingBookings: (j['pendingBookings'] as num?)?.toInt() ?? 0,
      crowd: j['crowd'] as String?,
      crowdPercent: (j['crowdPercent'] as num?)?.toInt(),
      keepPer100: d('keepPer100'),
      payoutMethod: j['payoutMethod'] as String? ?? '',
      payoutNumber: j['payoutNumber'] as String? ?? '',
      phone: j['phone'] as String? ?? '',
      email: j['email'] as String? ?? '',
    );
  }
}

/// The host's money (from /host/earnings/): totals and each payout.
class HostEarnings {
  final double paidOut;
  final double awaiting;
  final double gross;
  final double fees;
  final double net;
  final List<SettlementBatch> payouts;
  const HostEarnings({this.paidOut = 0, this.awaiting = 0, this.gross = 0, this.fees = 0, this.net = 0, this.payouts = const []});

  factory HostEarnings.fromJson(Map<String, dynamic> j) {
    double d(String k) => (j[k] as num?)?.toDouble() ?? 0;
    return HostEarnings(
      paidOut: d('paidOut'),
      awaiting: d('awaiting'),
      gross: d('gross'),
      fees: d('fees'),
      net: d('net'),
      payouts: (j['results'] as List? ?? [])
          .whereType<Map>()
          .map((m) => SettlementBatch.fromJson(Map<String, dynamic>.from(m)))
          .toList(),
    );
  }
}

/// Platform figures for the admin overview (from /staff/overview/).
class StaffOverview {
  final int hosts;
  final int unverifiedHosts;
  final int liveListings;
  final int listingsAwaitingApproval;
  final int bookingsThisMonth;
  final double grossThisMonth;
  final double feesThisMonth;
  final int failedPayouts;
  final List<({String name, String crowd, int percent, int listings})> destinations;
  final List<PendingApproval> approvals;

  const StaffOverview({
    this.hosts = 0,
    this.unverifiedHosts = 0,
    this.liveListings = 0,
    this.listingsAwaitingApproval = 0,
    this.bookingsThisMonth = 0,
    this.grossThisMonth = 0,
    this.feesThisMonth = 0,
    this.failedPayouts = 0,
    this.destinations = const [],
    this.approvals = const [],
  });

  factory StaffOverview.fromJson(Map<String, dynamic> j) {
    int i(String k) => (j[k] as num?)?.toInt() ?? 0;
    double d(String k) => (j[k] as num?)?.toDouble() ?? 0;
    return StaffOverview(
      hosts: i('hosts'),
      unverifiedHosts: i('unverifiedHosts'),
      liveListings: i('liveListings'),
      listingsAwaitingApproval: i('listingsAwaitingApproval'),
      bookingsThisMonth: i('bookingsThisMonth'),
      grossThisMonth: d('grossThisMonth'),
      feesThisMonth: d('feesThisMonth'),
      failedPayouts: i('failedPayouts'),
      destinations: (j['destinations'] as List? ?? [])
          .whereType<Map>()
          .map((m) => (
                name: '${m['name']}',
                crowd: '${m['crowd']}',
                percent: (m['percent'] as num?)?.toInt() ?? 0,
                listings: (m['listings'] as num?)?.toInt() ?? 0,
              ))
          .toList(),
      approvals: (j['approvals'] as List? ?? [])
          .whereType<Map>()
          .map((m) => PendingApproval.fromJson(Map<String, dynamic>.from(m)))
          .toList(),
    );
  }
}
