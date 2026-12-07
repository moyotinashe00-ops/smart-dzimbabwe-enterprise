from django.contrib import admin
from .models import Operator, Storefront, Booking, Payment, Review


@admin.register(Operator)
class OperatorAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "location",
        "province",
        "devolution_boost",
        "phone_number",
        "preferred_language",
        "is_active",
        "created_at",
    )
    list_filter = ("province", "preferred_language", "is_active")
    search_fields = ("full_name", "location", "province", "phone_number")


@admin.register(Storefront)
class StorefrontAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "operator",
        "service_type",
        "price",
        "currency",
        "is_active",
        "created_at",
    )
    list_filter = ("service_type", "is_active")
    search_fields = ("title", "operator__full_name", "operator__location")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = (
        "guest_name",
        "storefront",
        "operator",
        "rating",
        "is_verified_guest",
        "ai_flagged_spam",
        "created_at",
    )
    list_filter = ("rating", "is_verified_guest", "ai_flagged_spam")
    search_fields = ("guest_name", "reviewer_name", "storefront__title", "operator__full_name")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "guest_name",
        "storefront",
        "operator",
        "num_people",
        "total_amount",
        "booking_date",
        "status",
        "created_at",
    )
    list_filter = ("status", "booking_date")
    search_fields = ("guest_name", "tourist_name", "guest_email", "tourist_email")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    inlines = []  # set below once SplitLineInline is defined
    list_display = (
        "reference",
        "booking",
        "method",
        "amount",
        "currency",
        "status",
        "created_at",
    )
    list_filter = ("method", "status")
    search_fields = ("reference",)


from .models import Destination, PayoutBatch, PayoutLedger, SplitLine  # noqa: E402


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ("name", "province", "tier", "daily_capacity", "devolution_boost", "is_active")
    list_editable = ("tier", "daily_capacity", "is_active")
    list_filter = ("tier", "province", "is_active")
    search_fields = ("name", "aliases", "province")
    prepopulated_fields = {"slug": ("name",)}


class SplitLineInline(admin.TabularInline):
    model = SplitLine
    extra = 0
    can_delete = False
    readonly_fields = ("party", "label", "rate", "amount", "is_reversal", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.action(description="Refund selected payments (records reversal lines, cancels unpaid host payouts)")
def refund_payments(modeladmin, request, queryset):
    from .engines.splits import SplitEngine

    engine = SplitEngine()
    n = 0
    for payment in queryset.filter(status="success"):
        engine.reverse(payment)
        n += 1
    modeladmin.message_user(request, f"{n} payment(s) marked refunded. Send the money back through Paynow.")


class PayoutLedgerInline(admin.TabularInline):
    model = PayoutLedger
    fk_name = "batch"
    extra = 0
    can_delete = False
    fields = ("operator", "amount", "payout_channel", "payout_phone", "status", "transfer_reference")
    readonly_fields = ("operator", "amount", "payout_channel", "payout_phone")


@admin.register(PayoutBatch)
class PayoutBatchAdmin(admin.ModelAdmin):
    list_display = ("reference", "status", "total_amount", "entry_count", "created_at", "processed_at")
    list_filter = ("status",)
    inlines = [PayoutLedgerInline]


@admin.register(PayoutLedger)
class PayoutLedgerAdmin(admin.ModelAdmin):
    list_display = ("operator", "amount", "payout_channel", "status", "batch_reference", "created_at")
    list_filter = ("status", "payout_channel")
    search_fields = ("operator__full_name", "batch_reference", "payment__reference")


PaymentAdmin.inlines = [SplitLineInline]
PaymentAdmin.actions = [refund_payments]
PaymentAdmin.readonly_fields = ("gross_amount", "platform_fee", "net_operator_amount", "receipt_number", "paid_at", "raw_ipn_response")
