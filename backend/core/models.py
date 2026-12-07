import re
from django.conf import settings
from decimal import Decimal
from django.db import models
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _


LANGUAGE_CHOICES = [
    ("sn", "Shona"),
    ("nd", "Ndebele"),
    ("en", "English"),
]

SERVICE_TYPE_CHOICES = [
    ("homestay", _("Homestay / Accommodation")),
    ("guide", _("Local Guide / Tour")),
    ("artisan", _("Artisan / Craft")),
    ("experience", _("Cultural Experience")),
    ("other", _("Other")),
]

BOOKING_STATUS_CHOICES = [
    ("pending", _("Pending")),
    ("confirmed", _("Confirmed")),
    ("completed", _("Completed")),
    ("cancelled", _("Cancelled")),
]

PAYMENT_METHOD_CHOICES = [
    ("ecocash", "EcoCash Mobile Money"),
    ("onemoney", "OneMoney Mobile Money"),
    ("innbucks", "Innbucks Mobile Money"),
    ("card", "International Card"),
]

PAYMENT_STATUS_CHOICES = [
    ("pending", "Pending"),
    ("success", "Success"),
    ("failed", "Failed"),
    ("refunded", "Refunded"),
    ("partially_refunded", "Partly refunded"),
]

RATING_CHOICES = [(i, str(i)) for i in range(1, 6)]



PAYOUT_METHOD_CHOICES_OPERATOR = [
    ("ecocash", "EcoCash"),
    ("innbucks", "Innbucks"),
    ("onemoney", "OneMoney"),
]


DESTINATION_TIER_CHOICES = [
    ("hub", "Established hub"),
    ("emerging", "Emerging circuit"),
    ("remote", "Remote community"),
]


class Destination(models.Model):
    """A tourism circuit the decentralization engine reasons about.

    ``daily_capacity`` is the number of guest-visits per day the community
    can absorb comfortably. Load is measured against it, so a busy remote
    village and a busy Victoria Falls are compared fairly.
    """

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    province = models.CharField(max_length=100)
    tier = models.CharField(max_length=12, choices=DESTINATION_TIER_CHOICES, default="emerging")
    latitude = models.FloatField()
    longitude = models.FloatField()
    daily_capacity = models.PositiveIntegerField(
        default=4, help_text="Guest visits per day this platform should comfortably route here"
    )
    themes = models.CharField(
        max_length=200, blank=True,
        help_text="Comma-separated themes used to suggest alternatives, e.g. water,heritage,wildlife",
    )
    aliases = models.CharField(max_length=255, blank=True, help_text="Comma-separated names operators type for this place")
    tagline = models.CharField(max_length=160, blank=True)
    image = models.CharField(max_length=200, blank=True, help_text="Static image path, e.g. core/img/destinations/falls.webp")
    devolution_boost = models.FloatField(default=1.0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def theme_list(self):
        return [t.strip().lower() for t in self.themes.split(",") if t.strip()]

    @property
    def image_small(self):
        return f"{self.image}-480.webp" if self.image else ""

    @property
    def image_large(self):
        return f"{self.image}-960.webp" if self.image else ""

    @classmethod
    def match(cls, text):
        """Best-effort match of free text (an operator's 'location') to a destination."""
        if not text:
            return None
        needle = text.strip().lower()
        if len(needle) < 3:
            return None
        for dest in cls.objects.filter(is_active=True):
            names = [dest.name.lower(), dest.slug.replace("-", " ")] + [
                a.strip().lower() for a in dest.aliases.split(",") if a.strip()
            ]
            if any(n and (n in needle or needle in n) for n in names):
                return dest
        return None


class Operator(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="operator_profile",
    )
    full_name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    phone_number = models.CharField(max_length=30, blank=True)
    location = models.CharField(max_length=100)
    province = models.CharField(max_length=100, blank=True)
    destination = models.ForeignKey(
        "Destination", on_delete=models.SET_NULL, null=True, blank=True, related_name="operators"
    )
    preferred_language = models.CharField(max_length=2, choices=LANGUAGE_CHOICES, default="sn")
    payout_number = models.CharField(max_length=30, blank=True)
    payout_method = models.CharField(max_length=20, choices=PAYOUT_METHOD_CHOICES_OPERATOR, blank=True)
    profile_picture = models.ImageField(upload_to="operators/", blank=True, null=True)
    email = models.EmailField(blank=True)
    is_verified = models.BooleanField(default=False, help_text="Identity and payout number checked by the platform")
    verified_at = models.DateTimeField(null=True, blank=True)
    devolution_boost = models.FloatField(default=1.0)
    embedding = models.JSONField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def ecocash_number(self):
        return self.payout_number

    @ecocash_number.setter
    def ecocash_number(self, value):
        self.payout_number = value

    @property
    def name(self):
        return self.full_name

    @name.setter
    def name(self, value):
        self.full_name = value

    def save(self, *args, **kwargs):
        if not self.destination_id and self.location:
            dest = Destination.match(self.location)
            if dest:
                self.destination = dest
                if not self.province:
                    self.province = dest.province
        super().save(*args, **kwargs)

    @property
    def initials(self):
        parts = [p for p in self.full_name.split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    def __str__(self):
        return f"{self.full_name} ({self.location})"


class Storefront(models.Model):
    operator = models.ForeignKey(Operator, on_delete=models.CASCADE, related_name="storefronts")
    raw_input_text = models.TextField()
    service_type = models.CharField(max_length=20, choices=SERVICE_TYPE_CHOICES, default="other")
    title = models.CharField(max_length=150)
    description = models.TextField()
    highlights = models.TextField(blank=True)
    image_file = models.ImageField(upload_to="storefronts/", blank=True, null=True)
    gallery_files = models.TextField(blank=True, help_text="Optional comma-separated photo file paths")
    panorama_file = models.ImageField(upload_to="storefronts/panoramas/", blank=True, null=True)
    video_file = models.FileField(upload_to="storefronts/videos/", blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    max_guests = models.PositiveIntegerField(default=8, help_text="Most guests per booking")
    voice_note = models.FileField(upload_to="storefronts/voice/", blank=True, null=True,
                                  help_text="The host's original voice description")
    is_approved = models.BooleanField(default=True, help_text="Cleared by platform review")
    is_featured = models.BooleanField(default=False)
    duration = models.CharField(max_length=60, blank=True, help_text="e.g. Half day, 1 night")
    embedding = models.JSONField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def destination(self):
        return self.operator.destination if self.operator_id else None

    @staticmethod
    def is_valid_media_input(value):
        """Check if value is a file path, not an external URL."""
        if value is None:
            return True
        text = str(value).strip()
        if not text:
            return True
        # Reject any external URLs
        return not re.match(r"^https?://", text, flags=re.IGNORECASE) and "://" not in text and not text.startswith("//")

    def clean(self):
        super().clean()
        # FileField validation happens automatically at the database level
        # No need to validate URLs since we're using FileField

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} — {self.operator.full_name}"

    @property
    def highlights_list(self):
        if not self.highlights:
            return []
        return [h.strip() for h in self.highlights.split(",") if h.strip()]

    @property
    def gallery_file_list(self):
        """Return list of web-accessible URLs for gallery photos."""
        if not self.gallery_files:
            return []
        items = [f.strip() for f in self.gallery_files.split(",") if f.strip()]
        urls = []
        for item in items:
            if item.startswith(("http://", "https://", "/")):
                urls.append(item)
            else:
                media_prefix = getattr(settings, "MEDIA_URL", "/media/").rstrip("/")
                urls.append(f"{media_prefix}/{item.lstrip('/')}")
        return urls

    @property
    def image_url(self):
        if self.image_file:
            try:
                return self.image_file.url
            except Exception:
                return ""
        return ""

    @property
    def all_photos(self):
        """Return list of all photos (main photo + gallery photos) for bento grid."""
        photos = []
        main_img = self.image_url
        if main_img:
            photos.append(main_img)
        for g in self.gallery_file_list:
            if g and g not in photos:
                photos.append(g)
        return photos

    @property
    def video_url(self):
        if self.video_file:
            try:
                return self.video_file.url
            except Exception:
                return ""
        return ""

    @property
    def panorama_url(self):
        if self.panorama_file:
            try:
                return self.panorama_file.url
            except Exception:
                return ""
        return ""

    @property
    def average_rating(self):
        reviews = self.reviews.filter(ai_flagged_spam=False)
        if not reviews.exists():
            return 0
        return round(sum(r.rating for r in reviews) / reviews.count(), 1)

    @property
    def review_count(self):
        return self.reviews.filter(ai_flagged_spam=False).count()


class Booking(models.Model):
    storefront = models.ForeignKey(
        Storefront,
        on_delete=models.CASCADE,
        related_name="bookings",
        null=True,
        blank=True,
    )
    operator = models.ForeignKey(
        Operator,
        on_delete=models.CASCADE,
        related_name="bookings",
        null=True,
        blank=True,
    )
    guest_name = models.CharField(max_length=255, blank=True)
    tourist_name = models.CharField(max_length=255, blank=True)
    guest_email = models.EmailField(blank=True)
    tourist_email = models.EmailField(blank=True)
    guest_phone = models.CharField(max_length=30, blank=True)
    tourist_country = models.CharField(max_length=100, blank=True)
    num_people = models.PositiveIntegerField(default=1)
    booking_date = models.DateField(null=True, blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=BOOKING_STATUS_CHOICES, default="pending")
    reference = models.CharField(max_length=16, unique=True, null=True, blank=True, editable=False)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.CharField(max_length=10, blank=True, choices=[
        ("guest", "Guest"), ("host", "Host"), ("admin", "Platform"), ("system", "System")])
    cancellation_reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def _new_reference():
        import secrets
        alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L — easy to read over the phone
        return "SDZ-" + "".join(secrets.choice(alphabet) for _ in range(6))

    def save(self, *args, **kwargs):
        if not self.reference:
            ref = self._new_reference()
            while Booking.objects.filter(reference=ref).exists():
                ref = self._new_reference()
            self.reference = ref
        if self.guest_name and not self.tourist_name:
            self.tourist_name = self.guest_name
        elif self.tourist_name and not self.guest_name:
            self.guest_name = self.tourist_name

        if self.guest_email and not self.tourist_email:
            self.tourist_email = self.guest_email
        elif self.tourist_email and not self.guest_email:
            self.guest_email = self.tourist_email

        if self.storefront and not self.operator_id:
            self.operator = self.storefront.operator

        if self.storefront and (not self.total_amount or self.total_amount == Decimal("0.00")):
            self.total_amount = self.storefront.price * Decimal(self.num_people)

        super().save(*args, **kwargs)

    def __str__(self):
        name = self.guest_name or self.tourist_name or "Guest"
        title = self.storefront.title if self.storefront else (self.operator.full_name if self.operator else "Listing")
        return f"Booking #{self.pk} — {name} → {title}"


class Review(models.Model):
    storefront = models.ForeignKey(
        Storefront,
        on_delete=models.CASCADE,
        related_name="reviews",
        null=True,
        blank=True,
    )
    operator = models.ForeignKey(
        Operator,
        on_delete=models.CASCADE,
        related_name="reviews",
        null=True,
        blank=True,
    )
    guest_name = models.CharField(max_length=255, blank=True)
    reviewer_name = models.CharField(max_length=255, blank=True)
    rating = models.IntegerField(choices=RATING_CHOICES, default=5)
    comment = models.TextField(blank=True)
    content = models.TextField(blank=True)
    is_verified_guest = models.BooleanField(default=False)
    ai_flagged_spam = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.guest_name and not self.reviewer_name:
            self.reviewer_name = self.guest_name
        elif self.reviewer_name and not self.guest_name:
            self.guest_name = self.reviewer_name

        if self.comment and not self.content:
            self.content = self.comment
        elif self.content and not self.comment:
            self.comment = self.content

        if self.storefront and not self.operator_id:
            self.operator = self.storefront.operator

        super().save(*args, **kwargs)

    def __str__(self):
        name = self.guest_name or self.reviewer_name or "Anonymous"
        target = self.storefront.title if self.storefront else (self.operator.full_name if self.operator else "Service")
        return f"{name} — {self.rating}★ on {target}"


class Payment(models.Model):
    booking = models.OneToOneField(
        Booking, on_delete=models.CASCADE, related_name="payment"
    )
    method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default="pending"
    )
    reference = models.CharField(max_length=40, unique=True)
        
    poll_url = models.CharField(max_length=500, blank=True)
    payer_phone = models.CharField(max_length=30, blank=True, help_text="Wallet that paid — refunds go back here")
    paynow_reference = models.CharField(max_length=100, blank=True, db_index=True)
    gross_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    platform_fee = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    net_operator_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    raw_ipn_response = models.JSONField(null=True, blank=True)
    receipt_number = models.CharField(max_length=24, unique=True, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment {self.reference} — {self.status}"


SPLIT_PARTY_CHOICES = [
    ("operator", "Host"),
    ("platform", "Platform commission"),
    ("community", "Community development levy"),
    ("processor", "Payment processing"),
]


class SplitLine(models.Model):
    """One line of how a guest payment was divided. Lines for a payment always sum to its gross."""

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="split_lines")
    party = models.CharField(max_length=12, choices=SPLIT_PARTY_CHOICES)
    label = models.CharField(max_length=120)
    rate = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    is_reversal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.payment.reference} · {self.party} {self.amount}"


PAYOUT_STATUS_CHOICES = [
    ("pending", "Pending"),
    ("processing", "Sending"),
    ("batched", "In a payout batch"),
    ("paid", "Paid"),
    ("failed", "Failed"),
    ("cancelled", "Cancelled"),
]


class PayoutBatch(models.Model):
    reference = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=12, default="open", choices=[
        ("open", "Ready to send"), ("paid", "Paid"), ("partial", "Partly paid"),
    ])
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    entry_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.reference

class PayoutLedger(models.Model):
    operator = models.ForeignKey(Operator, on_delete=models.PROTECT, related_name="payouts")
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="payout_entries")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payout_channel = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    payout_phone = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=20, default="pending", choices=PAYOUT_STATUS_CHOICES)
    batch = models.ForeignKey("PayoutBatch", on_delete=models.SET_NULL, null=True, blank=True, related_name="entries")
    batch_reference = models.CharField(max_length=100, blank=True, db_index=True)
    transfer_reference = models.CharField(max_length=100, blank=True)
    kind = models.CharField(max_length=12, default="payout", choices=[
        ("payout", "Booking payout"), ("adjustment", "Refund recovery")])
    note = models.CharField(max_length=200, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=300, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payout {self.amount} to {self.operator} ({self.status})"


class AvailabilityBlock(models.Model):
    """Dates a host can't take guests for a listing (both dates inclusive)."""

    storefront = models.ForeignKey(Storefront, on_delete=models.CASCADE, related_name="blocks")
    start_date = models.DateField()
    end_date = models.DateField()
    note = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_date"]

    def __str__(self):
        return f"{self.storefront} blocked {self.start_date}–{self.end_date}"


REFUND_STATUS_CHOICES = [
    ("pending", "Queued"),
    ("processing", "Sending"),
    ("refunded", "Refunded"),
    ("manual", "Needs manual refund"),
    ("failed", "Failed — retrying"),
    ("none", "No refund due"),
]


class Refund(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="refunds")
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    percent = models.PositiveSmallIntegerField(default=100)
    reason = models.CharField(max_length=300, blank=True)
    requested_by = models.CharField(max_length=10, default="guest")
    status = models.CharField(max_length=12, choices=REFUND_STATUS_CHOICES, default="pending")
    channel = models.CharField(max_length=20, blank=True)
    destination = models.CharField(max_length=60, blank=True, help_text="Wallet number or card reference")
    gateway = models.CharField(max_length=20, blank=True)
    gateway_reference = models.CharField(max_length=100, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Refund {self.amount} for {self.booking.reference} ({self.status})"


class NotificationLog(models.Model):
    channel = models.CharField(max_length=10, choices=[("email", "Email"), ("sms", "SMS")])
    to = models.CharField(max_length=254)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    status = models.CharField(max_length=10, default="sent")
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


PROVIDER_CHOICES = [
    ("mock", "Simulated (testing)"),
    ("manual", "Manual — staff send money and record it"),
    ("ecocash", "EcoCash Open API"),
    ("http", "Payment aggregator (HTTP API)"),
]


class PlatformSettings(models.Model):
    """Single row of settings staff can change without a deploy. Access with PlatformSettings.load()."""

    # Split policy (fractions of the guest's payment)
    commission_hub = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0800"))
    commission_emerging = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0650"))
    commission_remote = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0500"))
    commission_default = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0800"))
    community_levy = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0200"))
    fee_card = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0350"))
    fee_ecocash = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0250"))
    fee_onemoney = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0250"))
    fee_innbucks = models.DecimalField(max_digits=5, decimal_places=4, default=Decimal("0.0250"))

    # Host payouts
    instant_payouts = models.BooleanField(default=True, help_text="Send each host's share as soon as the guest pays")
    min_payout = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("1.00"),
                                     help_text="Smaller balances wait for the next payout")
    payout_provider = models.CharField(max_length=10, choices=PROVIDER_CHOICES, default="mock")
    payout_hold_hours = models.PositiveSmallIntegerField(default=0, help_text="Delay before paying hosts (0 = instant)")

    # Cancellations and refunds
    auto_refunds = models.BooleanField(default=True, help_text="Send refunds automatically when a booking is cancelled")
    refund_provider = models.CharField(max_length=10, choices=PROVIDER_CHOICES, default="mock")
    full_refund_hours = models.PositiveSmallIntegerField(default=48, help_text="Cancel at least this long before the visit for a full refund")
    partial_refund_hours = models.PositiveSmallIntegerField(default=24)
    partial_refund_percent = models.PositiveSmallIntegerField(default=50)
    unpaid_booking_hold_minutes = models.PositiveSmallIntegerField(default=60)

    # Marketplace
    allow_new_hosts = models.BooleanField(default=True)
    require_listing_approval = models.BooleanField(default=False, help_text="New listings stay hidden until staff approve them")
    sms_notifications = models.BooleanField(default=True)
    support_email = models.EmailField(default="support@smartdzimbabwe.co.zw")
    support_phone = models.CharField(max_length=30, default="+263 242 000 000")
    support_whatsapp = models.CharField(max_length=30, blank=True)
    announcement = models.CharField(max_length=200, blank=True, help_text="Shown at the top of every public page")

    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        verbose_name = "Platform settings"
        verbose_name_plural = "Platform settings"

    def __str__(self):
        return "Platform settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        from django.core.cache import cache
        cache.delete("platform_settings")

    @classmethod
    def load(cls):
        from django.core.cache import cache
        if getattr(settings, "TESTING", False):  # tests roll back the DB; never serve a stale cached row
            return cls.objects.get_or_create(pk=1)[0]
        obj = cache.get("platform_settings")
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set("platform_settings", obj, 60)
        return obj

    def refund_percent_for(self, hours_before_visit):
        if hours_before_visit >= self.full_refund_hours:
            return 100
        if hours_before_visit >= self.partial_refund_hours:
            return self.partial_refund_percent
        return 0
