from rest_framework import serializers
from .models import Operator, Storefront, Booking, Payment, Review


class OperatorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Operator
        fields = [
            "id",
            "full_name",
            "description",
            "phone_number",
            "location",
            "province",
            "devolution_boost",
            "preferred_language",
            "ecocash_number",
            "is_active",
            "created_at",
        ]


class StorefrontSerializer(serializers.ModelSerializer):
    operator_name = serializers.CharField(source="operator.full_name", read_only=True)
    location = serializers.CharField(source="operator.location", read_only=True)

    class Meta:
        model = Storefront
        fields = [
            "id",
            "operator",
            "operator_name",
            "location",
            "raw_input_text",
            "service_type",
            "title",
            "description",
            "highlights",
            "image_file",
            "price",
            "currency",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["service_type", "title", "description", "price", "currency"]


class StorefrontGenerateSerializer(serializers.Serializer):
    operator = serializers.PrimaryKeyRelatedField(queryset=Operator.objects.all())
    raw_input_text = serializers.CharField()


class BookingSerializer(serializers.ModelSerializer):
    operator_id = serializers.PrimaryKeyRelatedField(
        queryset=Operator.objects.filter(is_active=True),
        source="operator",
        write_only=True,
    )
    operator_name = serializers.CharField(source="operator.full_name", read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id",
            "operator_id",
            "operator_name",
            "guest_name",
            "guest_email",
            "guest_phone",
            "total_amount",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at", "operator_name"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "booking",
            "method",
            "amount",
            "currency",
            "status",
            "reference",
            "created_at",
        ]
        read_only_fields = ["status", "reference"]


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = [
            "id",
            "storefront",
            "operator",
            "guest_name",
            "reviewer_name",
            "rating",
            "comment",
            "content",
            "is_verified_guest",
            "ai_flagged_spam",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]
