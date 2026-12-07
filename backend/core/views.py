import json
from decimal import Decimal
import logging

from django.db import transaction
from rest_framework.decorators import permission_classes
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from django.db.models import Sum

from .models import PayoutLedger
from .services.paynow_service import PaynowPaymentService, PaynowServiceError

logger = logging.getLogger(__name__)
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from .models import Operator, Storefront, Booking, Payment, Review
from .serializers import (
    OperatorSerializer,
    StorefrontSerializer,
    StorefrontGenerateSerializer,
    BookingSerializer,
    PaymentSerializer,
)
from .ai_engine import (
    StorefrontGenerator,
    DemandRouter,
    generate_storefront_from_text,
    get_demand_routing,
    vectorize_text,
)
from .engines.decentralization import DecentralizationEngine
from .engines.splits import PayoutService, SplitEngine
from .models import Destination
from rest_framework.permissions import IsAuthenticatedOrReadOnly


class SearchOperatorsView(APIView):
    def get(self, request):
        query = request.GET.get("q", "").strip()
        if not query:
            return Response(
                {"error": "Search query 'q' is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        operators = Operator.objects.filter(is_active=True)
        operator_list = list(operators)

        if not operator_list:
            return Response({"results": []}, status=status.HTTP_200_OK)

        router = DemandRouter()
        ranked_results = router.rank_operators(query, operator_list)
        return Response({"results": ranked_results}, status=status.HTTP_200_OK)


class OnboardOperatorView(APIView):
    """Bulk/field-agent onboarding. Staff only — public sign-up goes through /onboard/."""
    permission_classes = [IsAdminUser]

    def post(self, request):
        raw_transcript = request.data.get("raw_transcript")
        province = request.data.get("province", "Unknown")

        if not raw_transcript:
            return Response(
                {"error": "raw_transcript is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            profile = StorefrontGenerator.generate_profile(raw_transcript)
            if isinstance(profile, str):
                try:
                    profile_data = json.loads(profile)
                except Exception:
                    profile_data = {"name": "Community Operator", "description": profile, "price": 15.0}
            else:
                profile_data = profile

            name = profile_data.get("name") or profile_data.get("title") or "Community Operator"
            description = profile_data.get("description", raw_transcript)
            price = Decimal(str(profile_data.get("price", 15.0)))
            service_type = profile_data.get("service_type", "other")
            highlights = profile_data.get("highlights", "")
            image_url = profile_data.get("image_url", "")

            router = DemandRouter()
            embedding_vector = router.vectorize_text(description or name)

            devolved_provinces = [
                "masvingo", "manicaland", "matabeleland south", 
                "matabeleland north", "nyanga", "great zimbabwe", "bulawayo"
            ]
            boost = 1.5 if province.lower() in devolved_provinces else 1.0

            new_operator = Operator.objects.create(
                full_name=name,
                description=description,
                location=province,
                province=province,
                devolution_boost=boost,
                embedding=embedding_vector,
            )

            storefront = Storefront.objects.create(
                operator=new_operator,
                raw_input_text=raw_transcript,
                service_type=service_type,
                title=profile_data.get("title", name),
                description=description,
                highlights=highlights,
                price=price,
                embedding=embedding_vector,
            )

            return Response(
                {
                    "message": "Storefront successfully created via AI.",
                    "operator_id": new_operator.id,
                    "storefront_id": storefront.id,
                    "profile": profile_data,
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            logger.exception("API onboarding failed")
            return Response(
                {"error": "Could not create the storefront."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class GuestCheckoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = BookingSerializer(data=request.data)

        if serializer.is_valid():
            booking = serializer.save(status="pending")
            checkout_url = request.build_absolute_uri(f"/booking/{booking.id}/checkout/")

            return Response(
                {
                    "message": "Booking created. Redirecting to secure payment.",
                    "booking_id": booking.id,
                    "checkout_url": checkout_url,
                    "booking_reference": booking.reference,
                    "booking_details": serializer.data,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class SubmitReviewView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        storefront_id = request.data.get("storefront_id")
        guest_name = request.data.get("guest_name", "Anonymous").strip()
        try:
            rating = min(5, max(1, int(request.data.get("rating", 5))))
        except (TypeError, ValueError):
            return Response({"error": "rating must be 1-5."}, status=status.HTTP_400_BAD_REQUEST)
        comment = request.data.get("comment", "").strip()[:2000]
        booking_reference = (request.data.get("booking_reference") or "").strip().upper()

        if not storefront_id:
            return Response(
                {"error": "storefront_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            storefront = Storefront.objects.get(pk=storefront_id)
        except Storefront.DoesNotExist:
            return Response({"error": "Storefront not found."}, status=status.HTTP_404_NOT_FOUND)

        from .ai_engine import AIModerationEngine
        mod_result = AIModerationEngine.analyze_guest_review(comment)
        is_spam = mod_result.get("is_spam", False) or not mod_result.get("is_safe", True)

        is_verified = bool(booking_reference) and Booking.objects.filter(
            storefront=storefront,
            reference=booking_reference,
            status__in=("confirmed", "completed"),
        ).exists()

        review = Review.objects.create(
            storefront=storefront,
            operator=storefront.operator,
            guest_name=guest_name,
            reviewer_name=guest_name,
            rating=rating,
            comment=comment,
            content=comment,
            ai_flagged_spam=is_spam,
            is_verified_guest=is_verified,
        )

        return Response(
            {
                "message": "Review submitted successfully.",
                "review_id": review.id,
                "moderation": mod_result,
                "is_verified_guest": is_verified,
                "ai_flagged_spam": is_spam,
            },
            status=status.HTTP_201_CREATED,
        )


class ModerateReviewView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        review_text = request.data.get("review_text", "")
        from .ai_engine import AIModerationEngine
        analysis = AIModerationEngine.analyze_guest_review(review_text)
        return Response(analysis, status=status.HTTP_200_OK)


class OperatorViewSet(viewsets.ModelViewSet):
    """Operator records hold phone and payout numbers, so only staff can read or change them."""
    queryset = Operator.objects.all().order_by("-created_at")
    serializer_class = OperatorSerializer
    permission_classes = [IsAdminUser]


class StorefrontViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Storefront.objects.filter(is_active=True).select_related("operator").order_by("-created_at")
    serializer_class = StorefrontSerializer
    permission_classes = [AllowAny]

    @action(detail=False, methods=["post"], url_path="generate", permission_classes=[IsAuthenticated])
    def generate(self, request):
        input_serializer = StorefrontGenerateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        operator = input_serializer.validated_data["operator"]
        if not request.user.is_staff and operator.user_id != request.user.id:
            return Response({"error": "You can only create listings for your own operator profile."}, status=403)
        raw_text = input_serializer.validated_data["raw_input_text"]

        structured = generate_storefront_from_text(raw_text)
        structured.pop("image_url", None)
        embedding_vec = vectorize_text(structured.get("description", raw_text))

        storefront = Storefront.objects.create(
            operator=operator,
            raw_input_text=raw_text,
            embedding=embedding_vec,
            **structured,
        )
        return Response(StorefrontSerializer(storefront).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="search")
    def search(self, request):
        """Ranked by the decentralization engine, with the reasons shown to guests."""
        query = request.GET.get("q", "").strip()
        engine = DecentralizationEngine()
        ranked = engine.rank(self.get_queryset(), query=query)[:50]
        return Response({
            "query": query,
            "results": [
                {
                    "id": r["storefront"].id,
                    "title": r["storefront"].title,
                    "destination": r["destination"].name if r["destination"] else r["storefront"].operator.location,
                    "crowd_level": r["load"].level if r["load"] else None,
                    "price": str(r["storefront"].price),
                    "score": r["score"],
                    "components": r["components"],
                    "reasons": r["reasons"],
                }
                for r in ranked
            ],
        })

    @action(detail=False, methods=["get"], url_path="demand-routing", permission_classes=[IsAdminUser])
    def demand_routing(self, request):
        results = get_demand_routing(self.get_queryset())
        return Response(results)


class DestinationLoadView(APIView):
    """Public crowd levels — useful to guests and partner apps."""
    permission_classes = [AllowAny]

    def get(self, request):
        engine = DecentralizationEngine()
        report = engine.report()
        return Response({
            "spread_index": engine.spread_index(),
            "hub_share": round(engine.hub_share(), 4),
            "destinations": [
                {
                    "slug": l.destination.slug,
                    "name": l.destination.name,
                    "province": l.destination.province,
                    "tier": l.destination.tier,
                    "lat": l.destination.latitude,
                    "lng": l.destination.longitude,
                    "crowd_level": l.level,
                    "pressure": round(l.pressure, 3),
                    "listings": l.listing_count,
                    "alternatives": [a["destination"].slug for a in l.alternatives],
                }
                for l in report
            ],
        })


class SplitQuoteView(APIView):
    """Preview how a payment would be divided, e.g. for the checkout transparency panel."""
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            sf = Storefront.objects.select_related("operator__destination").get(pk=request.GET.get("storefront"))
            people = max(1, int(request.GET.get("people", 1)))
        except (Storefront.DoesNotExist, ValueError, TypeError):
            return Response({"error": "storefront and people are required."}, status=400)
        q = SplitEngine().quote(sf.price * people, request.GET.get("method", "card"), sf.operator, sf.currency)
        return Response({
            "gross": str(q.gross),
            "currency": q.currency,
            "host_share_pct": q.host_share_pct,
            "lines": [{"party": l.party, "label": l.label, "amount": str(l.amount)} for l in q.lines],
        })


class BookingViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Booking.objects.select_related("storefront").order_by("-created_at")
    serializer_class = BookingSerializer
    permission_classes = [IsAdminUser]


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    """Payments are created only through the Paynow flow — never directly over the API."""
    queryset = Payment.objects.select_related("booking").order_by("-created_at")
    serializer_class = PaymentSerializer
    permission_classes = [IsAdminUser]


@api_view(["GET"])
@permission_classes([IsAdminUser])
def dashboard_stats(request):
    total_operators = Operator.objects.count()
    total_storefronts = Storefront.objects.filter(is_active=True).count()
    total_bookings = Booking.objects.count()
    confirmed_bookings = Booking.objects.filter(status="confirmed").count()
    total_revenue = sum(
        (p.amount for p in Payment.objects.filter(status="success")), Decimal("0")
    )
    by_location = {}
    for op in Operator.objects.all():
        by_location.setdefault(op.location, 0)
        by_location[op.location] += op.storefronts.filter(is_active=True).count()

    return Response(
        {
            "total_operators": total_operators,
            "total_storefronts": total_storefronts,
            "total_bookings": total_bookings,
            "confirmed_bookings": confirmed_bookings,
            "total_revenue": str(total_revenue),
            "storefronts_by_location": by_location,
        }
    )
# ----------------------------------------------------------------------
# Real Paynow integration (separate from the mock PaymentViewSet above)
# ----------------------------------------------------------------------

class InitiatePaynowPaymentView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        booking_id = request.data.get("booking_id")
        payment_method = request.data.get("payment_method")
        phone_number = request.data.get("phone_number")

        if payment_method not in ("card", "bank", "ecocash", "onemoney", "innbucks"):
            return Response({"error": "payment_method must be card, bank, ecocash, onemoney or innbucks."}, status=400)
        if payment_method in ("ecocash", "onemoney", "innbucks") and not phone_number:
            return Response({"error": "phone_number is required for mobile payments."}, status=400)

        try:
            booking = Booking.objects.select_related("storefront", "operator").get(pk=booking_id)
        except Booking.DoesNotExist:
            return Response({"error": "Booking not found."}, status=404)

        if booking.status != "pending":
            return Response({"error": "Booking is not in a payable state."}, status=400)

        service = PaynowPaymentService()
        try:
            if payment_method in ("card", "bank"):
                payment, redirect_url = service.initiate_web_payment(booking)
                instructions = "Redirect user to redirect_url."
            else:
                payment, redirect_url = service.initiate_mobile_payment(booking, phone_number, payment_method)
                instructions = "Prompt sent to the guest's phone."
        except PaynowServiceError as exc:
            logger.error("Paynow rejected payment for booking %s: %s", booking.id, exc)
            return Response({"status": "error", "message": str(exc)}, status=502)

        return Response(
            {
                "status": "success",
                "payment_reference": payment.reference,
                "redirect_url": redirect_url,
                "instructions": instructions,
            },
            status=201,
        )


@api_view(["POST"])
@permission_classes([AllowAny])
def paynow_webhook(request):
    """
    Paynow's IPN callback. Re-verifies via poll_url rather than trusting
    the ping body. Idempotent: a payment already 'success'/'failed' is a
    no-op on a repeat ping.
    """
    raw_payload = request.data.dict() if hasattr(request.data, "dict") else dict(request.data)
    reference = raw_payload.get("reference")

    if not reference:
        return Response(status=200)

    try:
        payment = Payment.objects.get(reference=reference)
    except Payment.DoesNotExist:
        logger.warning("IPN for unknown payment reference: %s", reference)
        return Response(status=200)

    if payment.status in ("success", "failed"):
        return Response(status=200)

    service = PaynowPaymentService()
    try:
        poll_result = service.check_payment_status(payment.poll_url)
    except Exception:
        logger.exception("Failed to verify Paynow status for %s", reference)
        return Response(status=200)

    with transaction.atomic():
        if getattr(poll_result, "paid", False):
            service.confirm_payment_and_create_payout(payment, raw_payload)
        else:
            service.mark_payment_failed(payment, raw_payload)

    return Response(status=200)


class PaynowPaymentStatusView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, payment_reference):
        try:
            payment = Payment.objects.select_related("booking", "booking__storefront", "booking__operator").get(reference=payment_reference)
        except Payment.DoesNotExist:
            return Response({"error": "Payment not found."}, status=404)

        if payment.status == "pending" and payment.poll_url:
            service = PaynowPaymentService()
            try:
                poll_result = service.check_payment_status(payment.poll_url, payment=payment)
                if getattr(poll_result, "paid", False):
                    service.confirm_payment_and_create_payout(payment, {"source": "poll"})
                    payment.refresh_from_db()
                elif getattr(poll_result, "status", "").lower() in ("cancelled", "failed"):
                    service.mark_payment_failed(payment, {"source": "poll"})
                    payment.refresh_from_db()
            except Exception:
                logger.exception("Poll check failed for %s", payment_reference)
        return Response(
            {
                "payment_reference": payment.reference,
                "status": payment.status,
                "method": payment.method,
                "gross_amount": str(payment.gross_amount) if payment.gross_amount else None,
                "platform_fee": str(payment.platform_fee) if payment.platform_fee else None,
                "net_operator_amount": str(payment.net_operator_amount) if payment.net_operator_amount else None,
            }
        )

class OperatorEarningsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        operator_id = request.GET.get("operator_id")
        if request.user.is_staff and operator_id:
            operator = Operator.objects.filter(pk=operator_id).first()
        else:
            operator = Operator.objects.filter(user=request.user).first()
        if operator is None:
            return Response({"error": "Operator not found."}, status=404)

        successful_payments = Payment.objects.filter(booking__operator=operator, status="success")
        payouts = PayoutLedger.objects.filter(operator=operator)

        totals = successful_payments.aggregate(gross=Sum("gross_amount"), commission=Sum("platform_fee"))
        paid_out = payouts.filter(status="paid").aggregate(total=Sum("amount"))["total"] or 0
        pending_balance = payouts.filter(status__in=("pending", "batched")).aggregate(total=Sum("amount"))["total"] or 0

        return Response(
            {
                "total_gross_earnings": str(totals["gross"] or 0),
                "total_commission_deducted": str(totals["commission"] or 0),
                "total_paid_out": str(paid_out),
                "pending_payout_balance": str(pending_balance),
            }
        )


class ProcessPayoutBatchView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        batch = PayoutService().build_batch(user=request.user)
        if batch is None:
            return Response({"status": "success", "batch_reference": None, "count": 0})
        return Response({
            "status": "success",
            "batch_reference": batch.reference,
            "count": batch.entry_count,
            "total": str(batch.total_amount),
            "transfers": [
                {**{k: (str(v) if k == "total" else v) for k, v in row.items()}}
                for row in PayoutService.transfers(batch)
            ],
        })


class TranscribeAudioView(APIView):
    """
    Signed-in hosts upload a voice note (recorded in the browser or a WhatsApp audio file).
    The audio is kept so it can be attached to the listing and played to guests; Gemini
    turns it into text. Returns a voice_token for the listing form either way.
    """
    permission_classes = [IsAuthenticated]
    MAX_MB = 15

    def post(self, request):
        import uuid
        from django.core.files.storage import default_storage

        audio_file = request.FILES.get("audio")
        if not audio_file:
            return Response({"error": "No audio file uploaded."}, status=status.HTTP_400_BAD_REQUEST)
        if audio_file.size > self.MAX_MB * 1024 * 1024:
            return Response({"error": f"Voice notes must be under {self.MAX_MB} MB."}, status=400)
        ctype = (audio_file.content_type or "").lower()
        if not (ctype.startswith("audio/") or ctype in ("video/webm", "video/mp4", "application/ogg", "application/octet-stream")):
            return Response({"error": "That file isn't an audio recording."}, status=400)

        ext = (audio_file.name.rsplit(".", 1)[-1].lower() if "." in audio_file.name else "webm")[:5]
        saved = default_storage.save(f"storefronts/voice/{uuid.uuid4().hex}.{ext}", audio_file)
        tokens = request.session.get("voice_tokens", [])
        request.session["voice_tokens"] = (tokens + [saved])[-10:]

        from .ai_engine import transcribe_audio
        with default_storage.open(saved, "rb") as fh:
            result = transcribe_audio(fh, filename=saved, language=request.POST.get("language"),
                                      mime_type=audio_file.content_type)
        payload = {
            "voice_token": saved,
            "voice_url": default_storage.url(saved),
            "status": result.get("status"),
            "transcript": result.get("text", ""),
            "original": result.get("original", ""),
            "language": result.get("language", request.POST.get("language") or ""),
        }
        if result.get("status") != "success":
            payload["error"] = result.get("error", "Transcription unavailable.")
        return Response(payload)
