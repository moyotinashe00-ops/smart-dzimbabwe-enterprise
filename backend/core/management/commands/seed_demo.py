"""
Seed a realistic demo: hosts across 13 circuits, ~250 bookings skewed towards
Victoria Falls (so the decentralization engine has something to rebalance),
payments split by the split engine, a paid payout batch and verified reviews.

    python manage.py seed_demo                      # demo data, random admin password
    python manage.py seed_demo --admin-password X   # set the 'admin' password
"""
import random
import secrets
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.engines.splits import SplitEngine, receipt_number_for
from core.models import (
    Booking, Destination, Operator, Payment, PayoutBatch, PayoutLedger, Review, SplitLine, Storefront,
)

IMG = Path(settings.BASE_DIR) / "core" / "static" / "core" / "img" / "destinations"
DEMO_PASSWORD = "demo-tourism-2026"

HOSTS = [
    # name, username, destination slug, language, service_type, title, price, duration, max, photo, description, highlights
    ("Mai Chipo Nyoni", "chipo", "great-zimbabwe", "sn", "homestay",
     "Homestay below the Hill Complex", "35.00", "1 night", 4, "great-zimbabwe",
     "Sleep in a thatched rondavel ten minutes' walk from the Great Enclosure. Mai Chipo serves "
     "sadza with road-runner chicken, then tells the story of the Zimbabwe Bird by the fire.",
     "Breakfast included, Walking distance, Storytelling, Traditional"),
    ("Tendai Marufu", "tendai", "masvingo", "en", "artisan",
     "Carve a soapstone Zimbabwe Bird", "20.00", "3 hours", 6, "bird-carving",
     "Learn to rough out, file and polish serpentine with a third-generation carver. "
     "You leave with your own small bird, wrapped for travel.",
     "Take-home carving, Handmade, All tools supplied"),
    ("Sipho Ndlovu", "sipho", "matobo-hills", "nd", "guide",
     "Rhino tracking and San rock-art walk", "45.00", "Half day", 6, "matobo-hills",
     "Track white rhino on foot through the granite kopjes, then climb to Nswatugi cave to read "
     "San paintings that are thousands of years old.",
     "Wildlife, Rock art, Small groups"),
    ("Rudo Chikafu", "rudo", "victoria-falls", "en", "experience",
     "Zambezi sunset canoe and mbira evening", "55.00", "4 hours", 8, "victoria-falls",
     "Paddle the upper Zambezi in two-person canoes as the sun drops, then eat at Rudo's family "
     "homestead while her cousins play mbira.",
     "Sunset, Dinner included, Live mbira"),
    ("Farai Mutasa", "farai", "victoria-falls", "en", "guide",
     "Rainforest walk with a Leya storyteller", "30.00", "2 hours", 10, "victoria-falls",
     "Walk the rainforest trail through the spray with a Leya guide who explains how the falls "
     "shaped the people living beside them.",
     "Rainforest, Storytelling, Rain ponchos provided"),
    ("Nyasha Moyo", "nyasha", "nyanga", "sn", "guide",
     "Mutarazi skywalk and trout-stream hike", "28.00", "Full day", 6, "nyanga",
     "Cross the skywalk above Mutarazi Falls, then follow the Nyangombe river through pine and "
     "msasa woodland. Lunch of fresh trout at the homestead.",
     "Waterfall, Lunch included, Bird watching"),
    ("Blessing Dube", "blessing", "bulawayo", "nd", "experience",
     "Ndebele kitchen: isitshwala and amacimbi", "22.00", "3 hours", 8, "",
     "Cook isitshwala, umfushwa and crispy amacimbi in Blessing's backyard kitchen, and hear how "
     "Ndebele food changes with the seasons.",
     "Cooking class, Meal included, Family friendly"),
    ("Mainza Mudenda", "mainza", "binga", "en", "artisan",
     "BaTonga basket weaving and budima drums", "18.00", "Half day", 10, "",
     "Weave a small ilala-palm basket with the women's co-operative, then join the budima "
     "drum-and-horn circle on the lakeshore.",
     "Handmade, Community co-operative, Lake views"),
    ("Themba Nkomo", "themba", "hwange", "nd", "guide",
     "Village-to-pan walking safari", "60.00", "Full day", 4, "",
     "Walk from Ngamo village to a waterhole on the park boundary with a Nambya tracker. "
     "Elephant, sable and painted dogs are often seen.",
     "Walking safari, Lunch included, Wildlife"),
    ("Tariro Chingwaru", "tariro", "harare", "sn", "artisan",
     "Stone-sculpture studios of Harare", "25.00", "3 hours", 8, "stone-sculpture",
     "Visit three working sculpture studios and a garden gallery, meet the artists and see "
     "spring-stone and verdite pieces before they leave for collectors abroad.",
     "Studio visits, Meet the artists, Transport included"),
    ("Kudzai Sithole", "kudzai", "chimanimani", "sn", "homestay",
     "Farm cottage near Bridal Veil Falls", "30.00", "1 night", 5, "",
     "A two-room stone cottage on a working avocado farm, a short walk from Bridal Veil Falls. "
     "Mountain views and homemade bread.",
     "Breakfast included, Mountain views, Waterfall"),
    ("Esther Hlongwane", "esther", "gonarezhou", "en", "homestay",
     "Community camp under the Chilojo cliffs", "40.00", "1 night", 6, "",
     "Bush tents run by the Mahenye community trust, facing the red Chilojo cliffs across the "
     "Runde river. Guided walks at dawn.",
     "Dinner included, Wildlife, Community owned"),
    ("Chenai Mapfumo", "chenai", "kariba", "sn", "experience",
     "Night on a kapenta fishing rig", "35.00", "Evening", 4, "",
     "Join a kapenta crew as they lower their lights over Lake Kariba, then eat the first catch "
     "fried on deck.",
     "Sunset, Lake, Meal included"),
]

# Relative demand per destination — the hubs are deliberately overloaded.
DEMAND = {"victoria-falls": 140, "harare": 38, "great-zimbabwe": 26, "matobo-hills": 22, "nyanga": 14,
          "masvingo": 10, "bulawayo": 8, "hwange": 6, "binga": 3, "chimanimani": 3, "gonarezhou": 2, "kariba": 4}

GUESTS = [
    ("Amelia Clarke", "UK"), ("Jonas Weber", "Germany"), ("Lerato Dube", "South Africa"), ("Sarah Chen", "Australia"),
    ("David Okonkwo", "Nigeria"), ("Emily Watson", "USA"), ("Thandiwe Ncube", "Zimbabwe"), ("Marco Rossi", "Italy"),
    ("Priya Patel", "India"), ("Kenji Sato", "Japan"), ("Grace Mutasa", "Zimbabwe"), ("Lucas Martin", "France"),
    ("Ana Souza", "Brazil"), ("Tom Byrne", "Ireland"), ("Nomsa Khumalo", "South Africa"), ("Erik Larsen", "Norway"),
]

# Review pools per host (username) so every review fits the listing it's on.
REVIEWS = {
    "chipo": [(5, "Mai Chipo's fire-side story about the Zimbabwe Bird was the highlight of our whole trip."),
              (5, "We walked to the Great Enclosure before the tour buses arrived. Breakfast was superb."),
              (4, "Simple, spotless rondavel and the warmest welcome. Bring a torch for the night walk back.")],
    "tendai": [(5, "My carving is wonky but I love it. Tendai is a brilliant teacher."),
               (5, "Three hours flew by. Great for teenagers — ours didn't look at a phone once.")],
    "sipho": [(5, "Small group, patient guide, and we saw rhino within the first hour."),
              (5, "Sipho's knowledge of the San paintings at Nswatugi was extraordinary.")],
    "rudo": [(5, "Beautiful evening on the river. The mbira after dinner was unforgettable."),
             (4, "Hippos, a big orange sunset and the best sadza we had in Zimbabwe."),
             (5, "Rudo's family made us feel like guests, not customers.")],
    "farai": [(5, "Farai showed us viewpoints we would never have found alone. Bring the poncho!"),
              (4, "Great stories about the Leya people and the river. Busy at the main points, but worth it.")],
    "nyasha": [(5, "The skywalk is terrifying and wonderful. Fresh trout lunch was perfect."),
               (4, "Long day of walking but Nyasha paced it well. So many birds.")],
    "blessing": [(5, "Blessing's kitchen was the most fun afternoon of our trip. Amacimbi are delicious, honestly."),
                 (4, "Generous portions and great stories about Ndebele food through the seasons.")],
    "mainza": [(5, "The co-operative women were so welcoming, and every dollar goes straight to them."),
               (5, "The budima circle on the lakeshore at dusk — I still have the rhythm in my head.")],
    "themba": [(5, "Elephants at the pan within twenty metres, on foot. Themba kept us completely safe.")],
    "tariro": [(5, "Meeting the sculptors in their studios was far better than any gallery."),
               (4, "Well organised and the transport was easy. Came home with a small verdite piece.")],
    "kudzai": [(5, "Woke to mist over the mountains and fresh bread. Bridal Veil is a short, easy walk.")],
    "esther": [(5, "Waking up to the cliffs turning red at sunrise — worth the long drive.")],
    "chenai": [(4, "Unusual and brilliant. Kapenta straight off the net, under the stars.")],
}


class Command(BaseCommand):
    help = "Load realistic demo data for Smart Dzimbabwe."

    def add_arguments(self, parser):
        parser.add_argument("--admin-password", default=None)
        parser.add_argument("--host-password", default=None,
                            help="Password for the demo host accounts (default: the documented demo password).")
        parser.add_argument("--seed", type=int, default=42)

    @transaction.atomic
    def handle(self, *args, **opts):
        rng = random.Random(opts["seed"])
        today = timezone.localdate()
        host_pw = opts.get("host_password") or DEMO_PASSWORD

        from core.models import AvailabilityBlock, NotificationLog, Refund
        Refund.objects.all().delete()
        NotificationLog.objects.all().delete()
        AvailabilityBlock.objects.all().delete()
        SplitLine.objects.all().delete()
        PayoutLedger.objects.all().delete()
        PayoutBatch.objects.all().delete()
        Payment.objects.all().delete()
        Review.objects.all().delete()
        Booking.objects.all().delete()
        Storefront.objects.all().delete()
        Operator.objects.all().delete()
        User.objects.filter(is_superuser=False, is_staff=False).delete()

        dests = {d.slug: d for d in Destination.objects.all()}
        if not dests:
            self.stderr.write("No destinations — run `python manage.py migrate` first.")
            return

        storefronts = {}
        for (name, username, slug, lang, stype, title, price, duration, max_guests, photo, desc, hl) in HOSTS:
            dest = dests[slug]
            user = User.objects.create_user(username=username, password=host_pw)
            phone = f"+263 7{rng.randint(1, 8)} {rng.randint(100, 999)} {rng.randint(1000, 9999)}"
            payout_number = "+263 77 000 0000" if username == "themba" else phone
            op = Operator.objects.create(
                user=user, full_name=name, phone_number=phone, location=dest.name, destination=dest,
                province=dest.province, preferred_language=lang, payout_method=rng.choice(["ecocash", "ecocash", "onemoney", "innbucks"]),
                payout_number=payout_number, devolution_boost=dest.devolution_boost, description=desc,
                email=f"{username}@example.com", is_verified=username not in ("chenai", "esther"),
            )
            sf = Storefront(
                operator=op, raw_input_text=desc, service_type=stype, title=title, description=desc,
                highlights=hl, price=Decimal(price), duration=duration, max_guests=max_guests,
            )
            if photo:
                with open(IMG / f"{photo}-960.webp", "rb") as fh:
                    sf.image_file.save(f"seed-{username}.webp", File(fh), save=False)
            sf.save()
            storefronts.setdefault(slug, []).append(sf)
        self.stdout.write(f"  {len(HOSTS)} hosts and listings")

        # Bookings: spread over 30 days back to 60 days ahead, peaking around today.
        bookings = []
        for slug, n in DEMAND.items():
            for _ in range(n):
                sf = rng.choice(storefronts[slug])
                offset = int(rng.triangular(-30, 60, 2))
                visit = today + timedelta(days=offset)
                guest, country = rng.choice(GUESTS)
                people = min(sf.max_guests, rng.choice([1, 2, 2, 2, 3, 4]))
                b = Booking.objects.create(
                    storefront=sf, operator=sf.operator, tourist_name=guest, guest_email=f"{guest.split()[0].lower()}@example.com",
                    tourist_country=country, num_people=people, booking_date=visit,
                    total_amount=sf.price * people, status="pending",
                )
                # Booked between 2 and 30 days before the visit, never in the future.
                lead = rng.randint(2, 30)
                days_ago = max(0, -offset + lead) if offset < 0 else rng.randint(0, min(29, lead + 3))
                created = timezone.now() - timedelta(days=days_ago, hours=rng.randint(0, 23))
                Booking.objects.filter(pk=b.pk).update(created_at=created)
                b.created_at = created
                bookings.append(b)
        self.stdout.write(f"  {len(bookings)} bookings")

        engine = SplitEngine()
        ledger_entries = []
        for b in bookings:
            roll = rng.random()
            if roll < 0.06:
                continue  # abandoned at checkout
            method = rng.choice(["card", "card", "ecocash", "ecocash", "onemoney", "innbucks"])
            if roll < 0.10:
                Payment.objects.create(booking=b, method=method, amount=b.total_amount, gross_amount=b.total_amount,
                                       reference=f"SDE-{secrets.token_hex(5).upper()}", status="failed")
                Booking.objects.filter(pk=b.pk).update(status="cancelled")
                continue
            p = Payment.objects.create(
                booking=b, method=method, amount=b.total_amount, gross_amount=b.total_amount,
                payer_phone="" if method == "card" else f"07{rng.randint(1, 8)}{rng.randint(1000000, 9999999)}",
                currency="USD", reference=f"SDE-{secrets.token_hex(5).upper()}", status="success",
                paid_at=b.created_at + timedelta(minutes=4),
            )
            Payment.objects.filter(pk=p.pk).update(created_at=b.created_at)
            p.receipt_number = receipt_number_for(p)
            p.save(update_fields=["receipt_number"])
            engine.apply(p)
            status = "completed" if b.booking_date < today else "confirmed"
            Booking.objects.filter(pk=b.pk).update(status=status)
            op = b.operator
            entry = PayoutLedger.objects.create(
                operator=op, payment=p, amount=p.net_operator_amount,
                payout_channel=op.payout_method or "ecocash", payout_phone=op.payout_number, status="pending",
            )
            PayoutLedger.objects.filter(pk=entry.pk).update(created_at=b.created_at)
            entry.created_at = b.created_at
            ledger_entries.append(entry)

        # Automatic payouts: each host was paid shortly after each guest payment, one transfer per host per day.
        # Themba's wallet number is wrong, so his transfers failed and are waiting to retry.
        from collections import defaultdict
        groups = defaultdict(list)
        for e in ledger_entries:
            if e.created_at > timezone.now() - timedelta(hours=6):
                continue  # most recent payments: still on their way
            groups[(e.operator_id, e.created_at.date())].append(e)
        for (op_id, day), entries in groups.items():
            op = entries[0].operator
            if op.payout_number.endswith("0000"):
                PayoutLedger.objects.filter(pk__in=[e.pk for e in entries]).update(
                    status="failed", attempts=2, last_error="Simulated decline: wallet not registered",
                    next_attempt_at=timezone.now() + timedelta(minutes=15))
                continue
            total = sum((e.amount for e in entries), Decimal("0"))
            when = max(e.created_at for e in entries) + timedelta(minutes=2)
            batch = PayoutBatch.objects.create(reference=f"PAY-{day:%Y%m%d}-{secrets.token_hex(3).upper()}",
                                               status="paid", total_amount=total, entry_count=len(entries), processed_at=when)
            PayoutBatch.objects.filter(pk=batch.pk).update(created_at=when)
            PayoutLedger.objects.filter(pk__in=[e.pk for e in entries]).update(
                status="paid", batch=batch, batch_reference=batch.reference, processed_at=when,
                transfer_reference="SIM" + secrets.token_hex(5).upper())

        # Verified reviews from completed stays.
        done = list(Booking.objects.filter(status="completed").select_related("storefront", "operator__user"))
        rng.shuffle(done)
        used = set()
        n_reviews = 0
        for b in done:
            if (b.storefront_id, b.tourist_name) in used or n_reviews >= 30:
                continue
            pool = REVIEWS.get(b.operator.user.username, [])
            already = Review.objects.filter(storefront=b.storefront).count()
            if already >= len(pool):
                continue
            used.add((b.storefront_id, b.tourist_name))
            rating, text = pool[already]
            Review.objects.create(storefront=b.storefront, operator=b.operator, guest_name=b.tourist_name,
                                  rating=rating, comment=text, is_verified_guest=True)
            n_reviews += 1
        Review.objects.create(storefront=storefronts["victoria-falls"][0], guest_name="Promo Bot", rating=5,
                              comment="Earn crypto fast, whatsapp me for forex bonus", ai_flagged_spam=True)

        # Cancellations: early guest cancellations (full refund), a late one (partial), and a host cancellation.
        from core.engines.refunds import cancel_booking
        upcoming = list(Booking.objects.filter(status="confirmed", booking_date__gt=today + timedelta(days=3))
                        .select_related("storefront__operator").order_by("?")[:5])
        for i, b in enumerate(upcoming):
            by = "host" if i == 0 else "guest"
            cancel_booking(b, by=by, reason="Road to the homestead washed away" if by == "host" else "Change of plans")
        soon = Booking.objects.filter(status="confirmed", booking_date=today + timedelta(days=2)).first()
        if soon:
            cancel_booking(soon, by="guest", reason="Flight delayed")

        # Blocked dates and a listing waiting for staff approval.
        from core.models import AvailabilityBlock
        nyanga = storefronts["nyanga"][0]
        AvailabilityBlock.objects.create(storefront=nyanga, start_date=today + timedelta(days=20),
                                         end_date=today + timedelta(days=23), note="Family wedding")
        Storefront.objects.create(
            operator=storefronts["binga"][0].operator, title="Kapenta drying and fish-trap weaving",
            description="Spend a morning with the fishing families at Binga harbour, weaving traditional fish traps.",
            raw_input_text="Ndinopa...", service_type="experience", price=Decimal("15.00"), duration="Morning",
            is_approved=False,
        )
        Storefront.objects.filter(title__startswith="Homestay below").update(is_featured=True)

        admin_pw = opts["admin_password"] or secrets.token_urlsafe(10)
        admin, _ = User.objects.get_or_create(username="admin", defaults={"email": "admin@example.com"})
        admin.is_staff = admin.is_superuser = True
        admin.set_password(admin_pw)
        admin.save()

        from core.engines.decentralization import DecentralizationEngine
        de = DecentralizationEngine()
        de.apply_recommended_boosts()
        self.stdout.write(self.style.SUCCESS(
            f"Seeded. Spread index {de.spread_index():.2f}. "
            f"Admin login: admin / {admin_pw}   Host logins: chipo, sipho, rudo, ... / {'(set by --host-password)' if opts.get('host_password') else DEMO_PASSWORD}"
        ))
