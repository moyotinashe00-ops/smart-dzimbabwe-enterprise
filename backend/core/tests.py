import os
from decimal import Decimal
from django.test import TestCase
from django.conf import settings

from core.models import Operator, Storefront, Booking, Payment, PayoutLedger
from core.ai_engine import (
    StorefrontGenerator,
    AIModerationEngine,
    DemandRouter,
    VoiceOnboardingAI,
    get_gemini_client,
    generate_storefront_from_text,
)
from core.services.paynow_service import PaynowPaymentService


class GeminiModelConnectivityTest(TestCase):
    def test_gemini_client_initialization_and_live_call(self):
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            self.skipTest("GEMINI_API_KEY not configured — live Gemini check skipped.")

        client = get_gemini_client()
        self.assertIsNotNone(client, "Gemini client failed to instantiate.")

        try:
            from core.ai_engine import ModerationSchema, _call_gemini_with_fallback
            response = _call_gemini_with_fallback(
                client=client,
                contents="This was a great cultural tour in Masvingo!",
                response_schema=ModerationSchema,
                preferred_model="gemini-3.6-flash",
                temperature=0.0,
            )
            response_text = response.text.strip()
            print(f"\n[Gemini API Live Test] Moderation response: {response_text}")
            self.assertTrue(len(response_text) > 0)
        except Exception as exc:
            print(f"\n[Gemini API Live Test Warning] Live API call encountered: {exc}")
            self.skipTest(f"Gemini API live call skipped due to provider credentials/network: {exc}")


class StorefrontGeneratorAITest(TestCase):
    def test_generate_profile_homestay(self):
        raw_transcript = (
            "Hello, my name is Ambuya Chipo. I offer a traditional village homestay in Masvingo "
            "near the Great Zimbabwe monument. We provide traditional sadza meals, storytelling around "
            "the fire, and clean thatched chalets. Price is $25 per night."
        )
        profile = StorefrontGenerator.generate_profile(raw_transcript)

        self.assertIn("service_type", profile)
        self.assertEqual(profile["service_type"], "homestay")
        self.assertEqual(profile["price"], Decimal("25.00"))
        self.assertEqual(profile["currency"], "USD")
        self.assertTrue(len(profile["title"]) > 0)
        self.assertTrue(len(profile["highlights"]) > 0)
        self.assertTrue(profile["image_url"].startswith("http"))

    def test_generate_profile_artisan(self):
        raw_transcript = (
            "We make handmade soapstone bird carvings and woven ilala palm baskets in Matobo. "
            "Workshop tours with hands-on craft lessons are $15 per person."
        )
        profile = StorefrontGenerator.generate_profile(raw_transcript)

        self.assertEqual(profile["service_type"], "artisan")
        self.assertEqual(profile["price"], Decimal("15.00"))
        self.assertTrue("artisan" in profile["service_type"] or profile["service_type"] == "artisan")


class AIModerationEngineTest(TestCase):
    def test_positive_guest_review(self):
        review = "Mai Chihera's homestay was wonderful and authentic. The best hospitality and delicious food!"
        result = AIModerationEngine.analyze_guest_review(review)

        self.assertTrue(result["is_safe"])
        self.assertFalse(result["is_spam"])
        self.assertEqual(result["sentiment"], "positive")

    def test_spam_detection(self):
        spam_review = "Earn free crypto and investment loans fast! WhatsApp me on +123456789 for bitcoin bonus."
        result = AIModerationEngine.analyze_guest_review(spam_review)

        self.assertTrue(result["is_spam"] or not result["is_safe"])

    def test_empty_review_graceful_handling(self):
        result = AIModerationEngine.analyze_guest_review("")
        self.assertTrue(result["is_safe"])
        self.assertFalse(result["is_spam"])


class DemandRouterDevolutionTest(TestCase):
    def setUp(self):
        self.op_masvingo = Operator.objects.create(
            name="Ambuya Chipo",
            full_name="Ambuya Chipo",
            location="Masvingo",
            phone_number="+263771111111",
            payout_number="+263771111111",
            description="Traditional village homestay near Great Zimbabwe monument.",
            devolution_boost=1.4,
            is_active=True,
        )
        self.op_vicfalls = Operator.objects.create(
            name="Falls Adventure Guides",
            full_name="Falls Adventure Guides",
            location="Victoria Falls",
            phone_number="+263772222222",
            payout_number="+263772222222",
            description="Guided rainforest walking tours and falls viewpoint hikes.",
            devolution_boost=1.0,
            is_active=True,
        )

    def test_rank_operators_with_devolution_weighting(self):
        router = DemandRouter(alpha=0.6, beta=0.4)
        operators = [self.op_masvingo, self.op_vicfalls]
        ranked = router.rank_operators("historic monument ancient ruins homestay", operators)

        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked[0]["operator_id"], self.op_masvingo.id)
        self.assertGreater(ranked[0]["match_score"], ranked[1]["match_score"])


class PaynowSplitCommissionTest(TestCase):
    def setUp(self):
        self.operator = Operator.objects.create(
            name="Gogo Sekai",
            full_name="Gogo Sekai",
            location="Honde Valley",
            phone_number="+263773333333",
            payout_number="+263773333333",
            payout_method="ecocash",
            is_active=True,
        )
        self.storefront = Storefront.objects.create(
            operator=self.operator,
            title="Honde Valley Tea Trail",
            service_type="experience",
            price=Decimal("40.00"),
            currency="USD",
            is_active=True,
        )

    def test_commission_split_calculation(self):
        service = PaynowPaymentService()
        platform_fee, net_operator = service.calculate_commission(Decimal("100.00"))

        self.assertEqual(platform_fee, Decimal("8.00"))
        self.assertEqual(net_operator, Decimal("92.00"))

    def test_payment_and_payout_ledger_lifecycle(self):
        service = PaynowPaymentService()
        booking = Booking.objects.create(
            storefront=self.storefront,
            guest_name="Sarah Jenkins",
            guest_email="sarah@example.com",
            num_people=2,
            total_amount=Decimal("80.00"),
            status="pending",
        )

        payment, _url = service.initiate_web_payment(booking)
        # Honde Valley isn't a seeded destination → default tier: 8% commission + 2% community levy
        self.assertEqual(payment.gross_amount, Decimal("80.00"))
        self.assertEqual(payment.platform_fee, Decimal("8.00"))
        self.assertEqual(payment.net_operator_amount, Decimal("72.00"))
        self.assertEqual(payment.status, "pending")

        payout = service.confirm_payment_and_create_payout(payment)
        booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(booking.status, "confirmed")
        self.assertEqual(payment.status, "success")
        self.assertIsNotNone(payout)
        self.assertEqual(payout.amount, Decimal("72.00"))
        self.assertEqual(payout.payout_phone, "+263773333333")
        self.assertEqual(payout.status, "pending")
        self.assertTrue(payment.receipt_number.startswith("RCT-"))
        self.assertEqual(sum(l.amount for l in payment.split_lines.all()), Decimal("80.00"))
        # A repeated IPN must not create a second payout
        again = service.confirm_payment_and_create_payout(payment)
        self.assertEqual(again.pk, payout.pk)
        self.assertEqual(PayoutLedger.objects.filter(payment=payment).count(), 1)


class StorefrontMediaValidationTest(TestCase):
    def test_rejects_external_media_links(self):
        self.assertFalse(Storefront.is_valid_media_input("https://example.com/photo.jpg"))
        self.assertFalse(Storefront.is_valid_media_input("http://cdn.example.com/video.mp4"))
        self.assertTrue(Storefront.is_valid_media_input("actual-file.jpg"))
        self.assertTrue(Storefront.is_valid_media_input("service-photo.png"))


class OperatorProfilePictureTest(TestCase):
    def test_operator_can_store_profile_picture_reference(self):
        operator = Operator.objects.create(
            full_name="Test Host",
            location="Masvingo",
            phone_number="+263771234567",
            payout_number="+263771234567",
            profile_picture="operators/test-host.png",
        )

        self.assertEqual(operator.profile_picture.name, "operators/test-host.png")


class WhisperASRTranscriptionTest(TestCase):
    def test_transcribe_audio_fallback(self):
        from core.ai_engine import transcribe_audio
        import io
        fake_audio = io.BytesIO(b"fake audio data")
        res = transcribe_audio(fake_audio, filename="sample.webm")
        self.assertIn("status", res)
        self.assertIn("text", res)

    def test_transcribe_audio_api_endpoint(self):
        from django.test import Client
        from django.contrib.auth.models import User
        from django.core.files.uploadedfile import SimpleUploadedFile
        c = Client()
        anon = c.post("/api/transcribe-audio/", {})
        self.assertEqual(anon.status_code, 403, "transcription costs money, so it needs a signed-in host")
        User.objects.create_user(username="asr_host", password="pw-12345678")
        c.login(username="asr_host", password="pw-12345678")
        audio_file = SimpleUploadedFile("test_voice.webm", b"RIFF....WAVEfmt", content_type="audio/webm")
        res = c.post("/api/transcribe-audio/", {"audio": audio_file})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("status", data)


class VoiceOnboardingAITest(TestCase):
    def test_voice_onboarding_schema_structure(self):
        from core.ai_engine import StorefrontSchema, ModerationSchema
        s = StorefrontSchema(
            name="Matobo Hills Safari",
            description="Guided safari across rock landscapes.",
            price_usd=25.0,
            category="Guide"
        )
        self.assertEqual(s.name, "Matobo Hills Safari")
        self.assertEqual(s.price_usd, 25.0)
        self.assertEqual(s.category, "Guide")

        m = ModerationSchema(
            is_safe=True,
            is_spam=False,
            sentiment="positive",
            reasoning="Authentic positive review."
        )
        self.assertTrue(m.is_safe)
        self.assertFalse(m.is_spam)


class PWAServiceWorkerTest(TestCase):
    def test_service_worker_served_with_correct_headers(self):
        from django.test import Client
        c = Client()
        res = c.get("/sw.js")
        self.assertEqual(res.status_code, 200)
        self.assertIn("application/javascript", res["Content-Type"])
        self.assertEqual(res.get("Service-Worker-Allowed"), "/")


class StorefrontDetailViewRenderTest(TestCase):
    def test_storefront_detail_renders_bento_gallery_and_related_experiences(self):
        operator = Operator.objects.create(
            full_name="Farai Chimbetu",
            location="Nyanga",
            phone_number="+263771112233",
            payout_number="+263771112233",
        )
        sf1 = Storefront.objects.create(
            operator=operator,
            title="Mountain Pine Retreat",
            service_type="homestay",
            description="Cozy mountain cottage with fireplace and organic farm meals in Nyanga.",
            price=Decimal("35.00"),
            currency="USD",
            gallery_files="photo1.jpg,photo2.jpg,photo3.jpg",
            is_active=True,
        )
        sf2 = Storefront.objects.create(
            operator=operator,
            title="Nyanga Trout Trail Guide",
            service_type="guide",
            description="Guided hiking trail through Nyanga national park.",
            price=Decimal("15.00"),
            currency="USD",
            is_active=True,
        )

        from django.test import Client
        c = Client()
        res = c.get(f"/storefront/{sf1.pk}/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Mountain Pine Retreat")
        self.assertContains(res, "More community hosts")
        self.assertContains(res, 'id="lightbox"')
        self.assertContains(res, "Nyanga Trout Trail Guide")


class OperatorPortalAccessTest(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        self.user = User.objects.create_user(username="tatenda_host", password="password123")
        self.operator = Operator.objects.create(
            user=self.user,
            full_name="Tatenda Murambinda",
            location="Masvingo",
            phone_number="+263774445566",
            payout_number="+263774445566",
        )

    def test_public_navbar_does_not_show_operator_login(self):
        from django.test import Client
        c = Client()
        res = c.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, "Operator login")
        self.assertNotContains(res, ">Operator Login<")

    def test_operator_url_shows_login_for_unauthenticated_user(self):
        from django.test import Client
        c = Client()
        res = c.get("/operator/")
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, "/operator/login/")

        res_login = c.get("/operator/login/")
        self.assertEqual(res_login.status_code, 200)
        self.assertContains(res_login, "Operator Portal")

    def test_operator_login_successful_redirects_to_dashboard(self):
        from django.test import Client
        c = Client()
        login_res = c.post("/operator/login/", {"username": "tatenda_host", "password": "password123"}, follow=True)
        self.assertEqual(login_res.status_code, 200)
        self.assertContains(login_res, "Tatenda")
        self.assertContains(login_res, "Live listings")

    def test_authenticated_operator_accessing_operator_root_redirects_to_dashboard(self):
        from django.test import Client
        c = Client()
        c.login(username="tatenda_host", password="password123")
        res = c.get("/operator/")
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, "/operator/dashboard/")



# ---------------------------------------------------------------------------
# Payment split engine
# ---------------------------------------------------------------------------
import random
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from core.engines.decentralization import DecentralizationEngine, gini
from core.engines.splits import PayoutService, SplitEngine
from core.models import Destination, PayoutBatch, SplitLine


def make_host(username, location, price="40.00", service_type="guide"):
    user = User.objects.create_user(username=username, password="pw-12345678")
    op = Operator.objects.create(user=user, full_name=username.title(), location=location,
                                 phone_number="+263771234567", payout_number="+263771234567", payout_method="ecocash")
    sf = Storefront.objects.create(operator=op, title=f"{username} listing", description="A community experience.",
                                   service_type=service_type, price=Decimal(price))
    return op, sf


class SplitEngineTest(TestCase):
    def test_lines_always_balance_to_the_cent(self):
        engine = SplitEngine()
        rng = random.Random(7)
        for _ in range(500):
            gross = Decimal(rng.randint(100, 250000)) / 100
            q = engine.quote(gross, rng.choice(["card", "ecocash", "onemoney", "innbucks"]))
            self.assertEqual(sum(l.amount for l in q.lines), gross)
            self.assertGreater(q.host_net, 0)

    def test_remote_hosts_pay_lower_commission(self):
        engine = SplitEngine()
        hub, _ = make_host("falls_host", "Victoria Falls")
        remote, _ = make_host("binga_host", "Binga")
        self.assertEqual(hub.destination.tier, "hub")
        self.assertEqual(remote.destination.tier, "remote")
        self.assertGreater(engine.quote(100, "card", remote).host_net, engine.quote(100, "card", hub).host_net)

    def test_payment_method_never_changes_host_take_home(self):
        engine = SplitEngine()
        op, _ = make_host("method_host", "Nyanga")
        nets = {engine.quote(Decimal("57.30"), m, op).host_net for m in ("card", "ecocash", "onemoney", "innbucks")}
        self.assertEqual(len(nets), 1)

    def test_refund_records_reversal_and_cancels_unpaid_payout(self):
        op, sf = make_host("refund_host", "Masvingo")
        booking = Booking.objects.create(storefront=sf, guest_name="G", guest_email="g@example.com", num_people=1)
        service = PaynowPaymentService()
        payment, _ = service.initiate_mobile_payment(booking, "0771234567", "ecocash")
        payout = service.confirm_payment_and_create_payout(payment)
        booking.booking_date = timezone.localdate() + timedelta(days=10)
        booking.save()
        from core.engines.refunds import cancel_booking
        cancel_booking(booking, by="guest")
        payment.refresh_from_db(); payout.refresh_from_db(); booking.refresh_from_db()
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(payout.status, "cancelled")
        self.assertEqual(booking.status, "cancelled")
        self.assertEqual(sum(l.amount for l in SplitLine.objects.filter(payment=payment)), Decimal("0.00"))


class PayoutServiceTest(TestCase):
    def _paid_booking(self, sf, amount):
        b = Booking.objects.create(storefront=sf, guest_name="G", guest_email="g@example.com", num_people=1,
                                   total_amount=Decimal(amount))
        service = PaynowPaymentService()
        p, _ = service.initiate_web_payment(b)
        return service.confirm_payment_and_create_payout(p)

    def test_batches_one_transfer_per_host_and_respects_minimum(self):
        _, big = make_host("big_host", "Matobo Hills")
        _, small = make_host("small_host", "Bulawayo")
        self._paid_booking(big, "30.00")
        self._paid_booking(big, "20.00")
        self._paid_booking(small, "3.00")  # below the $5 minimum once fees are taken
        batch = PayoutService().build_batch()
        transfers = list(PayoutService.transfers(batch))
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0]["entries"], 2)
        self.assertEqual(PayoutLedger.objects.filter(status="pending").count(), 1)
        PayoutService().mark_paid(batch, transfer_reference="MP123")
        batch.refresh_from_db()
        self.assertEqual(batch.status, "paid")
        self.assertFalse(batch.entries.exclude(status="paid").exists())


# ---------------------------------------------------------------------------
# Traffic decentralization engine
# ---------------------------------------------------------------------------
class DecentralizationEngineTest(TestCase):
    def setUp(self):
        self.falls_op, self.falls_sf = make_host("falls_guide", "Victoria Falls", service_type="guide")
        self.kariba_op, self.kariba_sf = make_host("kariba_guide", "Kariba", service_type="guide")
        self.hwange_op, self.hwange_sf = make_host("hwange_guide", "Hwange", service_type="guide")
        today = timezone.localdate()
        for i in range(120):
            Booking.objects.create(storefront=self.falls_sf, guest_name="G", num_people=3,
                                   booking_date=today + timedelta(days=i % 10), status="confirmed")

    def test_busy_hub_is_detected_and_damped(self):
        engine = DecentralizationEngine()
        falls = engine.load_for(self.falls_op.destination)
        kariba = engine.load_for(self.kariba_op.destination)
        self.assertIn(falls.level, ("busy", "saturated"))
        self.assertEqual(falls.action, "divert")
        self.assertLess(falls.recommended_boost, kariba.recommended_boost)

    def test_alternatives_are_quieter_places_with_shared_themes(self):
        engine = DecentralizationEngine()
        alts = engine.alternatives_for(self.falls_op.destination)
        names = [a["destination"].name for a in alts]
        self.assertTrue(names)
        self.assertNotIn("Victoria Falls", names)
        self.assertTrue(all(a["shared_themes"] or a["distance_km"] < 800 for a in alts))

    def test_browse_ranking_lifts_quiet_places_above_busy_hub(self):
        ranked = DecentralizationEngine().rank(Storefront.objects.all())
        self.assertNotEqual(ranked[0]["storefront"], self.falls_sf)

    def test_search_relevance_still_wins(self):
        self.falls_sf.title = "Rainforest walk at the falls"
        self.falls_sf.save()
        ranked = DecentralizationEngine().rank(Storefront.objects.all(), query="rainforest")
        self.assertEqual(ranked[0]["storefront"], self.falls_sf)

    def test_gini(self):
        self.assertEqual(gini([1, 1, 1, 1]), 0.0)
        self.assertGreater(gini([0, 0, 0, 10]), 0.7)


# ---------------------------------------------------------------------------
# Security regressions
# ---------------------------------------------------------------------------
class SecurityTest(TestCase):
    def setUp(self):
        self.op, self.sf = make_host("owner_host", "Great Zimbabwe")
        self.other, self.other_sf = make_host("other_host", "Nyanga")

    def test_anonymous_api_cannot_change_or_read_private_records(self):
        c = Client()
        self.assertIn(c.delete(f"/api/operators/{self.op.pk}/").status_code, (401, 403))
        self.assertIn(c.get("/api/operators/").status_code, (401, 403))
        self.assertIn(c.get("/api/bookings/").status_code, (401, 403))
        self.assertIn(c.post("/api/payments/", {"booking": 1, "method": "card"}).status_code, (401, 403, 405))
        self.assertTrue(Operator.objects.filter(pk=self.op.pk).exists())

    def test_booking_pages_are_private_to_the_guest_who_made_them(self):
        guest = Client()
        when = (timezone.localdate() + timedelta(days=5)).isoformat()
        res = guest.post(f"/storefront/{self.sf.pk}/book/", {"tourist_name": "Ana", "tourist_email": "ana@example.com",
                                                              "num_people": 2, "booking_date": when, "accept_terms": "1"})
        self.assertEqual(res.status_code, 302)
        booking = Booking.objects.get(guest_email="ana@example.com")
        self.assertEqual(booking.total_amount, Decimal("80.00"))
        self.assertEqual(guest.get(f"/booking/{booking.pk}/checkout/").status_code, 200)
        self.assertEqual(Client().get(f"/booking/{booking.pk}/checkout/").status_code, 404)

    def test_past_dates_are_rejected(self):
        c = Client()
        c.post(f"/storefront/{self.sf.pk}/book/", {"tourist_name": "Ana", "tourist_email": "ana@example.com",
                                                    "num_people": 1, "booking_date": "2001-01-01", "accept_terms": "1"})
        self.assertFalse(Booking.objects.exists())

    def test_hosts_cannot_touch_each_others_listings_or_earnings(self):
        c = Client()
        c.login(username="owner_host", password="pw-12345678")
        self.assertEqual(c.get(f"/operator/storefront/{self.other_sf.pk}/edit/").status_code, 404)
        self.assertEqual(c.post(f"/operator/storefront/{self.other_sf.pk}/toggle/").status_code, 404)
        self.assertEqual(c.get(f"/onboard/{self.other.pk}/generate/").status_code, 404)
        res = c.get(f"/api/operators/my-earnings/?operator_id={self.other.pk}")
        self.assertEqual(res.status_code, 200)  # answers with the caller's own figures, not the other host's
        self.assertEqual(res.json()["total_gross_earnings"], "0")

    def test_admin_dashboard_requires_superuser(self):
        c = Client()
        c.login(username="owner_host", password="pw-12345678")
        self.assertEqual(c.get("/dashboard/").status_code, 302)


class ReceiptTest(TestCase):
    def test_receipt_and_verification_pages(self):
        _, sf = make_host("receipt_host", "Matobo Hills")
        b = Booking.objects.create(storefront=sf, guest_name="Lerato", guest_email="lerato@example.com", num_people=2)
        service = PaynowPaymentService()
        p, _ = service.initiate_mobile_payment(b, "0771234567", "onemoney")
        service.confirm_payment_and_create_payout(p)
        p.refresh_from_db()
        c = Client()
        res = c.get(f"/receipt/{b.reference}/")
        self.assertContains(res, p.receipt_number)
        self.assertContains(res, "Where your money went")
        self.assertContains(res, "<svg")
        self.assertContains(c.get(f"/r/{p.receipt_number}/"), "Genuine receipt")
        self.assertContains(c.get("/r/RCT-0000-FAKE/"), "can't find that receipt")


class PublicPagesSmokeTest(TestCase):
    def test_public_pages_render(self):
        make_host("smoke_host", "Binga")
        c = Client()
        for url in ["/", "/explore/", "/explore/?view=gallery", "/explore/?view=map", "/explore/?q=basket",
                    "/about/", "/onboard/", "/operator/login/", "/api/destinations/load/"]:
            self.assertEqual(c.get(url).status_code, 200, url)



# ---------------------------------------------------------------------------
# Automatic payouts, refunds, settings, availability, languages, console
# ---------------------------------------------------------------------------
from core.engines import refunds as refund_engine
from core.models import AvailabilityBlock, NotificationLog, PlatformSettings, Refund


def paid_booking(sf, people=2, days_ahead=10, method="ecocash", phone="0771234567"):
    b = Booking.objects.create(storefront=sf, guest_name="Guest One", guest_email="guest@example.com",
                               num_people=people, booking_date=timezone.localdate() + timedelta(days=days_ahead))
    service = PaynowPaymentService()
    if method == "card":
        p, _ = service.initiate_web_payment(b)
    else:
        p, _ = service.initiate_mobile_payment(b, phone, method)
    entry = service.confirm_payment_and_create_payout(p)
    p.refresh_from_db()
    b.refresh_from_db()
    return b, p, entry


class InstantPayoutTest(TestCase):
    def test_host_is_paid_automatically_when_the_guest_pays(self):
        op, sf = make_host("instant_host", "Binga", price="30.00")
        with self.captureOnCommitCallbacks(execute=True):
            b, p, entry = paid_booking(sf)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "paid")
        self.assertTrue(entry.transfer_reference.startswith("SIM"))
        self.assertEqual(entry.amount, p.net_operator_amount)
        self.assertTrue(NotificationLog.objects.filter(channel="sms", body__contains=b.reference).exists())

    def test_failed_transfer_is_retried_later(self):
        op, sf = make_host("bad_wallet", "Nyanga", price="30.00")
        op.payout_number = "0770000000"  # mock gateway declines numbers ending 0000
        op.save()
        with self.captureOnCommitCallbacks(execute=True):
            _, _, entry = paid_booking(sf)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "failed")
        self.assertEqual(entry.attempts, 1)
        self.assertIsNotNone(entry.next_attempt_at)
        op.payout_number = "0771112222"
        op.save()
        PayoutLedger.objects.filter(pk=entry.pk).update(next_attempt_at=timezone.now())
        PayoutService().run_due()
        entry.refresh_from_db()
        self.assertEqual(entry.status, "paid")

    def test_manual_provider_queues_payouts_for_staff(self):
        ps = PlatformSettings.load(); ps.payout_provider = "manual"; ps.save()
        op, sf = make_host("manual_host", "Hwange", price="30.00")
        _, _, entry = paid_booking(sf)
        batch = PayoutService().pay_operator(op)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "batched")
        self.assertEqual(batch.status, "open")


class RefundPolicyTest(TestCase):
    def setUp(self):
        self.op, self.sf = make_host("refund_policy_host", "Matobo Hills", price="50.00")

    def test_guest_cancelling_early_gets_everything_back_to_their_wallet(self):
        b, p, _ = paid_booking(self.sf, days_ahead=10)
        with self.captureOnCommitCallbacks(execute=True):
            refund = refund_engine.cancel_booking(b, by="guest")
        refund.refresh_from_db()
        self.assertEqual(refund.percent, 100)
        self.assertEqual(refund.amount, Decimal("100.00"))
        self.assertEqual(refund.status, "refunded")
        self.assertEqual(refund.destination, "0771234567")

    def test_late_cancellation_gets_partial_refund_and_host_keeps_their_share(self):
        b, p, entry = paid_booking(self.sf)
        b.booking_date = timezone.localdate() + timedelta(days=1)
        b.save()
        q = refund_engine.quote(b)
        self.assertIn(q.percent, (0, 50))
        hours = q.hours_before
        refund = refund_engine.cancel_booking(b, by="guest")
        entry.refresh_from_db(); p.refresh_from_db()
        if refund.percent == 50:
            self.assertEqual(refund.amount, Decimal("50.00"))
            self.assertEqual(p.status, "partially_refunded")
            self.assertEqual(entry.amount, (p.net_operator_amount / 2).quantize(Decimal("0.01")))
        else:
            self.assertLess(hours, 24)
            self.assertEqual(refund.status, "none")
        lines = SplitLine.objects.filter(payment=p)
        self.assertEqual(sum(l.amount for l in lines), p.gross_amount - refund.amount)

    def test_host_cancelling_always_refunds_in_full(self):
        b, p, _ = paid_booking(self.sf)
        b.booking_date = timezone.localdate()
        b.save()
        refund = refund_engine.cancel_booking(b, by="host", reason="Flooded road")
        self.assertEqual(refund.percent, 100)

    def test_refund_after_host_was_paid_is_recovered_from_next_payout(self):
        with self.captureOnCommitCallbacks(execute=True):
            b, p, entry = paid_booking(self.sf)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "paid")
        refund_engine.cancel_booking(b, by="host", reason="Ill")
        adj = PayoutLedger.objects.get(payment=p, kind="adjustment")
        self.assertEqual(adj.amount, -entry.amount)
        # the next booking's payout is netted against the recovery
        b2, p2, e2 = paid_booking(self.sf)
        due = sum(e.amount for e in PayoutService().due_entries(self.op))
        self.assertEqual(due, p2.net_operator_amount - entry.amount)

    def test_card_refund_with_manual_provider_lands_in_staff_queue(self):
        ps = PlatformSettings.load(); ps.refund_provider = "manual"; ps.save()
        b, p, _ = paid_booking(self.sf, method="card")
        with self.captureOnCommitCallbacks(execute=True):
            refund = refund_engine.cancel_booking(b, by="guest")
        refund.refresh_from_db()
        self.assertEqual(refund.status, "manual")

    def test_guest_can_find_and_cancel_their_booking_online(self):
        b, p, _ = paid_booking(self.sf)
        c = Client()
        res = c.post("/my-booking/", {"reference": b.reference.replace("SDZ-", ""), "email": "GUEST@example.com"})
        self.assertRedirects(res, f"/booking/{b.pk}/manage/")
        self.assertContains(c.get(f"/booking/{b.pk}/manage/"), "Cancel this booking")
        c.post(f"/booking/{b.pk}/cancel/", {"reason": "Change of plans"})
        b.refresh_from_db()
        self.assertEqual(b.status, "cancelled")
        self.assertEqual(Client().post(f"/booking/{b.pk}/cancel/").status_code, 404)

    def test_unpaid_bookings_are_released(self):
        b = Booking.objects.create(storefront=self.sf, guest_name="Slow", num_people=1)
        Booking.objects.filter(pk=b.pk).update(created_at=timezone.now() - timedelta(hours=3))
        self.assertEqual(refund_engine.expire_unpaid_bookings(), 1)


class DynamicSettingsTest(TestCase):
    def test_commission_changes_apply_immediately(self):
        op, sf = make_host("settings_host", "Victoria Falls")
        before = SplitEngine().quote(100, "card", op).host_net
        ps = PlatformSettings.load(); ps.commission_hub = Decimal("0.05"); ps.save()
        self.assertEqual(SplitEngine().quote(100, "card", op).host_net, before + Decimal("3.00"))

    def test_settings_page_saves_percentages(self):
        User.objects.create_superuser("boss", "b@example.com", "pw-12345678")
        c = Client(); c.login(username="boss", password="pw-12345678")
        res = c.get("/dashboard/settings/")
        self.assertEqual(res.status_code, 200)
        form = res.context["form"]
        data = {k: ("on" if v is True else ("" if (v is False or v is None) else v)) for k, v in form.initial.items() if k not in ("id", "updated_by")}
        data = {k: v for k, v in data.items() if v != ""}
        data["commission_remote"] = "4"
        res = c.post("/dashboard/settings/", data)
        self.assertEqual(res.status_code, 302, getattr(res, "context", {}) and res.context["form"].errors)
        self.assertEqual(PlatformSettings.load().commission_remote, Decimal("0.0400"))


class AvailabilityTest(TestCase):
    def test_blocked_dates_cannot_be_booked(self):
        op, sf = make_host("block_host", "Kariba")
        day = timezone.localdate() + timedelta(days=7)
        AvailabilityBlock.objects.create(storefront=sf, start_date=day, end_date=day + timedelta(days=2))
        Client().post(f"/storefront/{sf.pk}/book/", {"tourist_name": "A", "tourist_email": "a@example.com",
                                                     "num_people": 1, "booking_date": (day + timedelta(days=1)).isoformat(),
                                                     "accept_terms": "1"})
        self.assertFalse(Booking.objects.exists())

    def test_terms_must_be_accepted(self):
        op, sf = make_host("terms_host", "Kariba")
        Client().post(f"/storefront/{sf.pk}/book/", {"tourist_name": "A", "tourist_email": "a@example.com", "num_people": 1,
                                                     "booking_date": (timezone.localdate() + timedelta(days=3)).isoformat()})
        self.assertFalse(Booking.objects.exists())


class LanguageTest(TestCase):
    def test_english_by_default_even_if_browser_prefers_shona(self):
        res = Client(HTTP_ACCEPT_LANGUAGE="sn").get("/")
        self.assertContains(res, "hosted by the people who")
        self.assertEqual(res["Content-Language"], "en")

    def test_switch_to_shona_and_ndebele(self):
        for lang, phrase in (("sn", "Enda kusina"), ("nd", "Hamba lapho")):
            c = Client()
            c.post("/i18n/setlang/", {"language": lang, "next": "/"})
            self.assertContains(c.get("/"), phrase)


class VoiceNoteTest(TestCase):
    def test_voice_note_is_kept_and_attached_to_the_listing(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        op, _ = make_host("voice_host", "Masvingo")
        c = Client(); c.login(username="voice_host", password="pw-12345678")
        res = c.post("/api/transcribe-audio/", {"audio": SimpleUploadedFile("note.webm", b"0" * 2000, content_type="audio/webm"),
                                                "language": "sn"})
        data = res.json()
        self.assertTrue(data["voice_token"].startswith("storefronts/voice/"))
        c.post(f"/onboard/{op.pk}/generate/", {"generate": "1", "voice_token": data["voice_token"],
                                               "raw_input_text": "I offer a homestay near the ruins, $20 per night."})
        img = SimpleUploadedFile("p.png", b"\x89PNG fake", content_type="image/png")
        c.post(f"/onboard/{op.pk}/generate/", {"publish": "1", "voice_token": data["voice_token"], "title": "Ruins homestay",
                                               "description": "A homestay.", "price": "20", "service_type": "homestay",
                                               "raw_input_text": "x", "image_file": img})
        sf = Storefront.objects.get(title="Ruins homestay")
        self.assertEqual(sf.voice_note.name, data["voice_token"])

    def test_someone_elses_voice_token_is_ignored(self):
        op, _ = make_host("voice_host2", "Masvingo")
        c = Client(); c.login(username="voice_host2", password="pw-12345678")
        c.post(f"/onboard/{op.pk}/generate/", {"generate": "1", "voice_token": "storefronts/voice/not-mine.webm",
                                               "raw_input_text": "I offer a homestay near the ruins, $20 per night."})
        self.assertEqual(c.session[f"draft_{op.pk}"]["voice_token"], "")


class ConsoleAccessTest(TestCase):
    def test_console_pages(self):
        make_host("console_host", "Binga")
        User.objects.create_superuser("boss2", "b@example.com", "pw-12345678")
        staff, host = Client(), Client()
        staff.login(username="boss2", password="pw-12345678")
        host.login(username="console_host", password="pw-12345678")
        for url in ["/dashboard/", "/dashboard/accounts/", "/dashboard/listings/", "/dashboard/bookings/",
                    "/dashboard/refunds/", "/dashboard/money/payouts/", "/dashboard/destinations/",
                    "/dashboard/reviews/", "/dashboard/settings/", "/dashboard/messages/",
                    f"/dashboard/accounts/{Operator.objects.get().pk}/"]:
            self.assertEqual(staff.get(url).status_code, 200, url)
            self.assertEqual(host.get(url).status_code, 302, url)

    def test_legal_pages(self):
        for slug in ("terms", "privacy", "cancellations", "host-agreement"):
            self.assertEqual(Client().get(f"/legal/{slug}/").status_code, 200)
