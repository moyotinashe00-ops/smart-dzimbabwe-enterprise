"""Tests for the phone apps' API (/api/mobile/v1/, core/mobile_api.py)."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from core.models import AvailabilityBlock, Booking, Destination, Operator, Payment, PayoutLedger, PlatformSettings, Storefront

API = "/api/mobile/v1/"
PASSWORD = "a-long-test-password-2026"


def tiny_png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), (20, 80, 58)).save(buf, "PNG")
    return SimpleUploadedFile("photo.png", buf.getvalue(), content_type="image/png")


class MobileApiBase(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # sign-in is rate limited; start each test with a clean count
        self.client = APIClient()
        self.dest = Destination.objects.filter(is_active=True).first() or Destination.objects.create(
            name="Masvingo Test", slug="masvingo-test", province="Masvingo", latitude=-20.07, longitude=30.83)
        self.host_user = User.objects.create_user("chipo", password=PASSWORD, email="chipo@example.com")
        self.op = Operator.objects.create(user=self.host_user, full_name="Mai Chipo", location=self.dest.name,
                                          destination=self.dest, phone_number="0771234567", payout_number="0771234567",
                                          payout_method="ecocash")
        self.sf = Storefront.objects.create(operator=self.op, raw_input_text="x", service_type="homestay",
                                            title="Homestay below the hill", description="Sleep in a rondavel.",
                                            highlights="Breakfast, Storytelling", price=Decimal("35.00"),
                                            duration="1 night", max_guests=4)
        self.staff = User.objects.create_user("admin", password=PASSWORD, is_staff=True)
        self.visit = (timezone.localdate() + timedelta(days=10)).isoformat()

    def book(self, **over):
        body = {"experienceId": self.sf.pk, "date": self.visit, "guests": 2, "name": "Tendai",
                "email": "tendai@example.com", "phone": "0772222222", "acceptTerms": True}
        body.update(over)
        return self.client.post(API + "bookings/", body, format="json")

    def sign_in(self, user="chipo", role="operator"):
        r = self.client.post(API + "auth/login/", {"username": user, "password": PASSWORD, "role": role}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + r.json()["token"])
        return r.json()


class ExperienceTests(MobileApiBase):
    def test_list_shows_live_listings_in_the_apps_shape(self):
        Storefront.objects.create(operator=self.op, raw_input_text="x", title="Hidden", description="d",
                                  price=Decimal("10"), is_active=False)
        r = self.client.get(API + "experiences/")
        self.assertEqual(r.status_code, 200)
        items = r.json()["results"]
        self.assertEqual([i["title"] for i in items], ["Homestay below the hill"])
        e = items[0]
        self.assertEqual(e["id"], str(self.sf.pk))
        self.assertEqual(e["pricePerPerson"], 35.0)
        self.assertEqual(e["category"], "Homestay")
        self.assertEqual(e["highlights"], ["Breakfast", "Storytelling"])
        self.assertEqual(e["durationHours"], 24)
        self.assertEqual(e["operatorName"], "Mai Chipo")

    def test_filter_by_type_and_detail(self):
        self.assertEqual(self.client.get(API + "experiences/?type=guide").json()["results"], [])
        d = self.client.get(API + f"experiences/{self.sf.pk}/").json()
        self.assertIn("blockedDates", d)
        self.assertIn("hostSharePercent", d)

    def test_photo_urls_are_absolute(self):
        self.sf.image_file = tiny_png()
        self.sf.save()
        e = self.client.get(API + "experiences/").json()["results"][0]
        self.assertTrue(e["imageUrl"].startswith("http://testserver/"))


class GuestBookingTests(MobileApiBase):
    def test_book_then_find_only_with_reference_and_email(self):
        r = self.book()
        self.assertEqual(r.status_code, 201, r.content)
        b = r.json()
        self.assertEqual(b["status"], "pending")
        self.assertEqual(b["amount"], 70.0)
        ref = b["reference"]
        self.assertEqual(self.client.get(API + f"bookings/{ref}/?email=TENDAI@example.com").status_code, 200)
        self.assertEqual(self.client.get(API + f"bookings/{ref}/?email=someone@else.com").status_code, 404)
        self.assertEqual(self.client.get(API + f"bookings/{ref}/").status_code, 404)

    def test_booking_checks(self):
        r = self.book(acceptTerms=False, guests=9, date="2000-01-01", email="nope")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(r.json()["fields"]), {"acceptTerms", "guests", "date", "email"})
        AvailabilityBlock.objects.create(storefront=self.sf, start_date=timezone.localdate(),
                                         end_date=timezone.localdate() + timedelta(days=30))
        self.assertIn("date", self.book().json()["fields"])

    def test_mobile_money_payment_confirms_after_the_phone_approves(self):
        b = self.book().json()
        ref, email = b["reference"], "tendai@example.com"
        r = self.client.post(API + f"bookings/{ref}/pay/", {"email": email, "method": "ecocash", "phone": "0772222222"},
                             format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["payment"]["status"], "pending")
        # Mock Paynow approves ~10 s after the prompt: age the payment instead of waiting.
        Payment.objects.filter(booking__reference=ref).update(created_at=timezone.now() - timedelta(seconds=30))
        s = self.client.get(API + f"bookings/{ref}/?email={email}").json()
        self.assertEqual(s["payment"]["status"], "success")
        self.assertEqual(s["status"], "confirmed")
        self.assertTrue(s["payment"]["receiptNumber"])
        self.assertTrue(s["split"])
        self.assertTrue(PayoutLedger.objects.filter(operator=self.op).exists())

    def test_pay_needs_a_phone_for_mobile_money(self):
        b = self.book().json()
        r = self.client.post(API + f"bookings/{b['reference']}/pay/",
                             {"email": "tendai@example.com", "method": "ecocash", "phone": "12"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_card_in_mock_mode_has_no_page_to_open(self):
        b = self.book().json()
        r = self.client.post(API + f"bookings/{b['reference']}/pay/",
                             {"email": "tendai@example.com", "method": "card"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["redirectUrl"])

    def test_cancel_paid_booking_refunds_in_full_well_ahead(self):
        b = self.book().json()
        ref, email = b["reference"], "tendai@example.com"
        self.client.post(API + f"bookings/{ref}/pay/", {"email": email, "method": "ecocash", "phone": "0772222222"},
                         format="json")
        Payment.objects.filter(booking__reference=ref).update(created_at=timezone.now() - timedelta(seconds=30))
        self.client.get(API + f"bookings/{ref}/?email={email}")
        r = self.client.post(API + f"bookings/{ref}/cancel/", {"email": email}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "cancelled")
        self.assertEqual(r.json()["refunds"][0]["amount"], 70.0)
        self.assertEqual(self.client.post(API + f"bookings/{ref}/cancel/", {"email": email}, format="json").status_code, 409)


class ReviewTests(MobileApiBase):
    def test_only_paid_bookings_can_be_reviewed_and_reviews_are_verified(self):
        b = self.book().json()
        ref, email = b["reference"], "tendai@example.com"
        r = self.client.post(API + f"bookings/{ref}/review/", {"email": email, "rating": 5, "text": "Lovely"}, format="json")
        self.assertEqual(r.status_code, 409)
        Booking.objects.filter(reference=ref).update(status="completed")
        r = self.client.post(API + f"bookings/{ref}/review/",
                             {"email": email, "rating": 4, "text": "Warm welcome and great food."}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        review = self.sf.reviews.get()
        self.assertTrue(review.is_verified_guest)
        self.assertEqual(review.rating, 4)
        self.assertEqual(self.client.get(API + "experiences/").json()["results"][0]["reviewCount"], 1)


class AuthTests(MobileApiBase):
    def test_sign_in_is_rate_limited(self):
        for _ in range(10):
            self.client.post(API + "auth/login/", {"username": "chipo", "password": "wrong"}, format="json")
        r = self.client.post(API + "auth/login/", {"username": "chipo", "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 429)

    def test_wrong_password_is_refused(self):
        r = self.client.post(API + "auth/login/", {"username": "chipo", "password": "wrong", "role": "operator"},
                             format="json")
        self.assertEqual(r.status_code, 401)
        self.assertFalse(Token.objects.exists())

    def test_host_signs_in_by_username_or_email(self):
        self.assertEqual(self.sign_in()["role"], "operator")
        r = self.client.post(API + "auth/login/", {"username": "chipo@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 200)

    def test_roles_are_enforced(self):
        r = self.client.post(API + "auth/login/", {"username": "chipo", "password": PASSWORD, "role": "admin"},
                             format="json")
        self.assertEqual(r.status_code, 403)
        r = self.client.post(API + "auth/login/", {"username": "admin", "password": PASSWORD, "role": "operator"},
                             format="json")
        self.assertEqual(r.status_code, 403)
        self.sign_in("admin", "admin")
        self.assertEqual(self.client.get(API + "host/me/").status_code, 403)

    def test_host_routes_need_a_token(self):
        self.assertEqual(self.client.get(API + "host/listings/").status_code, 401)

    def test_logout_ends_the_token(self):
        self.sign_in()
        self.client.post(API + "auth/logout/")
        self.assertEqual(self.client.get(API + "host/me/").status_code, 401)

    def test_register_creates_a_host_and_checks_input(self):
        r = self.client.post(API + "auth/register/", {"fullName": "", "phone": "1", "username": "chipo",
                                                      "password": "short"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertTrue({"fullName", "phone", "username", "password", "acceptTerms"} <= set(r.json()["fields"]))
        r = self.client.post(API + "auth/register/", {
            "fullName": "Anesu Carvings", "phone": "0773333333", "location": self.dest.name, "username": "anesu",
            "password": PASSWORD, "acceptTerms": True, "payoutMethod": "onemoney"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        op = Operator.objects.get(user__username="anesu")
        self.assertEqual(op.destination, self.dest)
        self.assertEqual(op.payout_method, "onemoney")
        self.assertTrue(r.json()["token"])

    def test_register_respects_paused_signups(self):
        ps = PlatformSettings.load()
        ps.allow_new_hosts = False
        ps.save()
        r = self.client.post(API + "auth/register/", {"fullName": "X"}, format="json")
        self.assertEqual(r.status_code, 403)


@override_settings(MEDIA_ROOT="/tmp/sdz-test-media")
class HostTests(MobileApiBase):
    def test_me_and_listings(self):
        self.sign_in()
        me = self.client.get(API + "host/me/").json()
        self.assertEqual(me["name"], "Mai Chipo")
        self.assertIn("keepPer100", me)
        items = self.client.get(API + "host/listings/").json()["results"]
        self.assertEqual(items[0]["status"], "published")

    def test_update_profile_and_payout_wallet(self):
        self.sign_in()
        r = self.client.patch(API + "host/me/", {"fullName": "Mai Chipo Homestays", "payoutMethod": "innbucks",
                                                 "payoutNumber": "0784444444"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["name"], "Mai Chipo Homestays")
        self.op.refresh_from_db()
        self.assertEqual((self.op.payout_method, self.op.payout_number), ("innbucks", "0784444444"))
        self.assertEqual(self.client.patch(API + "host/me/", {"payoutNumber": "12"}, format="json").status_code, 400)

    def test_draft_from_text_then_create_edit_and_add_photos(self):
        self.sign_in()
        r = self.client.post(API + "host/listings/", {"text": "I carve stone sculptures in Harare. Studio visits are $20 per person."},
                             format="json")
        draft = r.json()["draft"]
        self.assertTrue(draft["title"])
        r = self.client.post(API + "host/listings/", {"title": draft["title"], "description": draft["description"],
                                                      "price": draft["price"], "serviceType": draft["serviceType"],
                                                      "highlights": draft["highlights"], "duration": "3 hours"},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        pk = r.json()["id"]
        r = self.client.patch(API + f"host/listings/{pk}/", {"price": "22.50", "isActive": False}, format="json")
        self.assertEqual(r.json()["price"], 22.5)
        self.assertEqual(r.json()["status"], "draft")
        self.assertEqual(self.client.patch(API + f"host/listings/{pk}/", {"price": "0"}, format="json").status_code, 400)
        r = self.client.post(API + f"host/listings/{pk}/photos/", {"photos": [tiny_png(), tiny_png()]}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(r.json()["photos"]), 2)

    def test_listing_needs_approval_when_the_platform_says_so(self):
        ps = PlatformSettings.load()
        ps.require_listing_approval = True
        ps.save()
        self.sign_in()
        r = self.client.post(API + "host/listings/", {"title": "T", "description": "D", "price": 5}, format="json")
        self.assertEqual(r.json()["status"], "pending")

    def test_cannot_touch_another_hosts_listing(self):
        other = Operator.objects.create(full_name="Other", location="Harare")
        theirs = Storefront.objects.create(operator=other, raw_input_text="x", title="T", description="D", price=5)
        self.sign_in()
        self.assertEqual(self.client.patch(API + f"host/listings/{theirs.pk}/", {"price": 1}, format="json").status_code, 404)

    def test_delete_hides_a_listing_with_bookings(self):
        self.book()
        self.sign_in()
        r = self.client.delete(API + f"host/listings/{self.sf.pk}/").json()
        self.assertTrue(r["hidden"])
        self.assertTrue(Storefront.objects.filter(pk=self.sf.pk, is_active=False).exists())

    def test_bookings_complete_and_earnings(self):
        b = self.book().json()
        Booking.objects.filter(pk=b["id"]).update(status="confirmed")
        self.sign_in()
        rows = self.client.get(API + "host/bookings/").json()["results"]
        self.assertEqual(rows[0]["guestName"], "Tendai")
        r = self.client.post(API + f"host/bookings/{b['id']}/complete/")
        self.assertEqual(r.json()["status"], "completed")
        e = self.client.get(API + "host/earnings/").json()
        self.assertIn("results", e)


class StaffTests(MobileApiBase):
    def test_overview_and_operators(self):
        self.sign_in("admin", "admin")
        o = self.client.get(API + "staff/overview/").json()
        self.assertEqual(o["hosts"], 1)
        self.assertEqual(o["liveListings"], 1)
        ops = self.client.get(API + "staff/operators/").json()["results"]
        self.assertEqual(ops[0]["businessName"], "Mai Chipo")

    def test_pause_hides_listings_and_ends_the_hosts_session(self):
        Token.objects.create(user=self.host_user)
        self.sign_in("admin", "admin")
        r = self.client.post(API + f"staff/operators/{self.op.pk}/pause/", {"pause": True}, format="json")
        self.assertTrue(r.json()["isPaused"])
        self.assertFalse(Storefront.objects.get(pk=self.sf.pk).is_active)
        self.assertFalse(Token.objects.filter(user=self.host_user).exists())
        self.assertEqual(self.client.get(API + "experiences/").json()["results"], [])

    def test_approve_a_listing_waiting_for_review(self):
        Storefront.objects.filter(pk=self.sf.pk).update(is_approved=False)
        self.sign_in("admin", "admin")
        rows = self.client.get(API + "staff/listings/?status=pending").json()["results"]
        self.assertEqual([r["id"] for r in rows], [str(self.sf.pk)])
        r = self.client.post(API + f"staff/listings/{self.sf.pk}/action/", {"action": "approve"}, format="json")
        self.assertEqual(r.json()["status"], "published")
        self.assertEqual(self.client.get(API + "staff/listings/?status=pending").json()["results"], [])

    def test_hosts_cannot_use_staff_routes(self):
        self.sign_in()
        self.assertEqual(self.client.get(API + "staff/overview/").status_code, 403)


class SiteSetupTests(TestCase):
    def test_health_check(self):
        r = self.client.get("/healthz/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_prepare_site_creates_staff_once_and_seeds_only_an_empty_site(self):
        import os
        from unittest import mock
        from django.core.management import call_command
        env = {"DJANGO_ADMIN_USERNAME": "boss", "DJANGO_ADMIN_PASSWORD": PASSWORD, "SEED_DEMO": "1",
               "DEMO_HOST_PASSWORD": "another-long-password-1"}
        with mock.patch.dict(os.environ, env):
            call_command("prepare_site", stdout=open(os.devnull, "w"))
            self.assertTrue(User.objects.get(username="boss").is_staff)
            hosts = Operator.objects.count()
            self.assertGreater(hosts, 0)
            self.assertTrue(User.objects.get(username="chipo").check_password("another-long-password-1"))
            Storefront.objects.update(title="Changed by a real host")
            call_command("prepare_site", stdout=open(os.devnull, "w"))
            self.assertEqual(Operator.objects.count(), hosts)
            self.assertFalse(Storefront.objects.exclude(title="Changed by a real host").exists())


class AppsLinkTests(TestCase):
    def test_apps_page_points_at_the_downloads_and_the_footer_links_to_it(self):
        r = self.client.get("/apps/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("releases", r["Location"])
        self.assertContains(self.client.get("/"), 'href="/apps/"')


@override_settings(SERVE_MEDIA=True, MEDIA_ROOT="/tmp/sdz-test-media")
class MediaServingTests(TestCase):
    def test_photos_are_sent_with_their_image_type(self):
        import os
        from smart_dzimbabwe.urls import serve_media
        from django.test import RequestFactory
        os.makedirs("/tmp/sdz-test-media/storefronts", exist_ok=True)
        with open("/tmp/sdz-test-media/storefronts/x.webp", "wb") as fh:
            fh.write(b"RIFF0000WEBP")
        r = serve_media(RequestFactory().get("/media/storefronts/x.webp"), "storefronts/x.webp")
        self.assertEqual(r["Content-Type"], "image/webp")
