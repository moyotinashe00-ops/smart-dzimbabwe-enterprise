# Smart Dzimbabwe Enterprise

AI-powered inclusion platform for community-based tourism in Zimbabwe. Rural homestay hosts, indigenous guides, village artisans and cultural custodians list by voice, get booked online and are paid by mobile money. A traffic decentralization engine spreads visitors from saturated hubs to communities with room.

Built for the Sanganai/Hlanganani World Tourism Expo Scholastica Competition by Team Intellix Coders, Harare Institute of Technology.

---

## Quick start

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # DJANGO_DEBUG=1 for local work
python manage.py migrate                              # also seeds the 13 destinations
python manage.py seed_demo --admin-password choose-one
python manage.py runserver
```

| Who | Sign in at | Demo login |
|---|---|---|
| Guest | `/` | — |
| Host | `/operator/login/` | `chipo`, `sipho`, `rudo`, `nyasha`, `mainza`… / `demo-tourism-2026` |
| Platform admin | `/operator/login/` → `/dashboard/` | `admin` / the password you passed to `seed_demo` |

Without Paynow credentials, payments run in **mock mode**: mobile-money prompts auto-approve after ~10 seconds so you can walk the whole flow. Without `EMAIL_HOST_USER`, receipt emails print to the console. Without `GEMINI_API_KEY`, listing drafts and review moderation use the offline heuristics.

Run the tests with `python manage.py test core`.

**Background jobs** — run every few minutes in production (cron, systemd timer or your host's scheduler):

```bash
*/5 * * * *  python manage.py run_platform_tasks            # due payouts + retries, refunds, expire unpaid bookings
15 2 * * *   python manage.py run_platform_tasks --daily    # also rebalance destination ranking boosts
```

---

## What's in the box

### Guest experience
- **Landing page** — Victoria Falls video hero (1080p/720p chosen by screen and connection, paused off-screen, skipped on Save-Data), Great Zimbabwe framed in an arch, live "quiet this month" links.
- **Explore** — three views of the same ranked results: **Grid**, **3D gallery** (drag, swipe, arrow keys; falls back to a grid when reduced motion is on) and **Map** (pins coloured by crowd level). Filters for destination, type, price, "only quiet places" and sort.
- **Listing page** — adaptive photo grid with lightbox, host video, 360° link, crowd meter for the area, "want more space?" alternatives, rating breakdown, verified-stay reviews, sticky booking card with a live "goes to your host" figure.
- **Checkout → phone approval → receipt** — EcoCash, OneMoney, InnBucks or card via Paynow; the approval screen polls status; the printable receipt shows the full money split and a QR code that verifies at `/r/<receipt-number>/`. An HTML + text receipt email is sent.

### Host portal (`/operator/`)
Today (upcoming visits, money on its way, area crowd level, commission tier) · Listings (pause/publish, edit, media) · Bookings (mark visits completed) · Earnings (booking-by-booking ledger, payout statements) · Profile & payout wallet · New listing by voice (record in Shona/Ndebele/English → AI draft → check → publish).

### Languages
The whole guest and host experience is available in **English (default)**, **chiShona** and **isiNdebele** via the switcher in the header and portal. English stays the default for everyone until they choose otherwise (the browser's language is ignored). Legal pages show in English, with a note that the English version applies.

Translations live in `locale/translations_*.py` as English / chiShona / isiNdebele rows. Rebuild the catalogues after editing (no GNU gettext needed):

```bash
python manage.py build_translations          # validates placeholders + HTML, compiles .mo, writes locale/review_sheet.csv
```
> The Shona and Ndebele text is a careful first draft. Have a native speaker of each language go through `locale/review_sheet.csv` before launch.

### Money in, money out
- **Split on payment.** When Paynow confirms a payment, the split engine writes the host / community / processing / platform lines and the receipt is emailed.
- **Instant host payouts.** The host's share is sent straight to their EcoCash, OneMoney or InnBucks number on the payout provider set in **Settings**. Refund recoveries are netted in, and balances under the minimum roll forward. Failed transfers retry with backoff (5 min → 12 h) and show in **Host payouts**. Hosts get an SMS and a statement for every transfer.
- **Cancellations and refunds.** Guests cancel at **My booking** (`/my-booking/`) with their reference and email and see exactly what comes back first. Hosts cancel from their portal; staff cancel from **Bookings**. Refunds go automatically back to the wallet or card that paid. Partial refunds reverse the split pro rata, so the host keeps their share of the part that isn't refunded. If the host had already been paid, the amount is recovered from their next payout.
- **Providers** (Settings → payout / refund provider):

| Provider | What it does | Needs |
|---|---|---|
| Simulated | Moves no money; numbers ending `0000` fail so retries can be tested | nothing |
| Manual | Queues transfers for staff to send and record | nothing |
| EcoCash Open API | Refunds EcoCash payments to the payer's wallet. Host payouts need EcoCash bulk disbursement on your merchant account — until then they queue for staff | `ECOCASH_APP_ID`, `ECOCASH_API_KEY`, `ECOCASH_MERCHANT_CODE`, `pip install ecocash` |
| Aggregator (HTTP) | Any provider with payout + refund endpoints; request/response shape documented in `core/engines/gateways.py` | `MONEY_OUT_API_URL`, `MONEY_OUT_API_KEY` |

  Paynow's SDK collects money but has no payout or refund call, which is why money out goes through these adapters. Card refunds usually go back through the card network, or through Paynow's merchant dashboard when the provider can't send them.
- **SMS** through Africa's Talking (`AT_USERNAME`, `AT_API_KEY`); without credentials, messages are logged under **Messages sent**.

### Other additions
Booking terms consent, blocked dates per listing (shown to guests and enforced), `.ics` calendar download, unpaid bookings released after a configurable hold, privacy policy / terms / cancellation policy / host agreement (`/legal/…`), a site-wide announcement bar, voice notes kept and playable on listings (record in the browser or upload a WhatsApp voice note), host email alerts, and listing approval when enabled.

### Admin dashboard (`/dashboard/`)
Staff console sections: **Bookings** (search, cancel & refund), **Listings** (approve, feature, pause), **Accounts** (verify hosts, deactivate, reset passwords, add staff), **Host payouts** (pay now, failed retries, recoveries, transfers), **Refunds** (retry, record manual refunds), **Destinations** (capacity, tier, themes), **Reviews** (moderation queue), **Messages sent**, and **Settings** — commission per tier, community levy, processing fees, payout and refund providers, minimum payout, payout hold, cancellation windows, unpaid-booking hold, host sign-ups, listing approval, SMS, support contacts and the site announcement. All changes take effect without a deploy.

The overview shows guest payments, host / community / platform totals, bookings per day, revenue by destination, the **demand routing table and congestion map**, one-click boost rebalancing, **payout batching** with per-host transfers and CSV export, latest bookings, top hosts, flagged reviews.

---

## Traffic decentralization engine — `core/engines/decentralization.py`

1. **Load.** For each `Destination`, guest visits from bookings 30 days back to 60 days ahead, each weighted by `0.5 ^ (|days from today| / 14)`.
2. **Pressure** = weighted visits ÷ (`daily_capacity` × the same decay-weighted days). 1.0 = at comfortable capacity.
3. **Crowd level** — quiet < 0.35 ≤ steady < 0.70 ≤ busy < 1.0 ≤ very busy.
4. **Spread index** — Gini coefficient of pressure across destinations (0 even, 1 all in one place).
5. **Adaptive boost** = `1 + ½ × (capacity share − demand share) / capacity share` + tier prior (remote +0.15, hub −0.10), clamped to 0.6–1.8.
6. **Ranking score** (browse) = 0.32 quality (Bayesian average, prior 4.0 × 5 reviews) + 0.30 dispersal (low pressure + boost) + 0.22 appeal (log bookings) + 0.16 fair start (new hosts). Searching adds a 0.45 relevance term with Shona/English-aware synonyms, and unrelated listings are suppressed.
7. **Diversity re-rank** — each extra listing from the same destination costs 0.12, so one place can't fill the first page.
8. **Alternatives** for busy places: quieter destinations scored on shared themes (Jaccard), room and distance (haversine).

Every card shows the human-readable reason it ranked where it did. `POST /dashboard/rebalance/` (or the admin button) persists recommended boosts; run it daily from cron.

## Payment split engine — `core/engines/splits.py`

```
gross = host net + community levy + payment processing + platform net
```
- Integer-cent arithmetic; lines always sum to the gross (tested over 500 random amounts).
- Commission by destination tier: **hub 8% · emerging 6.5% · remote 5%**, plus a **2% community levy** — all configurable in `.env`.
- Processing fees come out of the platform's share, so a host's take-home never depends on how the guest paid. The processor rates in `DEFAULT_POLICY` are placeholders: set them to your Paynow contract.
- Refunds (Django admin action) add reversal lines and cancel unpaid host payouts; history is never deleted.
- **Payouts** are batched one transfer per host, with a minimum (`MIN_PAYOUT_USD`). Admins record each transfer reference, and hosts get a printable statement.

---

## API

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/storefronts/` · `/api/storefronts/<id>/` | public, read-only |
| GET | `/api/storefronts/search/?q=` | public — ranked results with score components and reasons |
| GET | `/api/destinations/load/` | public — crowd levels, spread index, alternatives |
| GET | `/api/splits/quote/?storefront=&people=&method=` | public — split preview |
| POST | `/api/bookings/checkout/` | public — creates a pending booking |
| POST | `/api/payments/initiate/` · GET `/api/payments/<ref>/status/` | public |
| POST | `/api/payments/paynow-webhook/` | Paynow IPN — re-verified via poll URL, idempotent |
| POST | `/api/reviews/submit/` | public — AI moderated; booking reference gives "verified" |
| POST | `/api/transcribe-audio/` | signed-in hosts |
| GET | `/api/operators/my-earnings/` | signed-in host (own figures only) |
| — | `/api/operators/`, `/api/bookings/`, `/api/payments/` | staff only |
| POST | `/api/admin/payouts/process-batch/`, `/api/operators/onboard/` | staff only |

### Phone apps — `/api/mobile/v1/` (`core/mobile_api.py`)

Used by the traveler and partner apps (github.com/moyotinashe00-ops/smart-dzimbabwe-enterprise). It calls the same
ranking, Paynow, split, refund and payout code as the website. Keys are camelCase. Hosts and staff sign in for a
token and send `Authorization: Token <key>`; guests never sign in — a booking is reached with its reference **and**
the email it was made with, as on **My booking**. Sign-in and sign-up are limited to 10 tries a minute.

| Method | Endpoint | Who |
|---|---|---|
| GET | `experiences/?q=&type=&destination=&crowd=quiet` · `experiences/<id>/` · `categories/` | anyone |
| POST | `bookings/` — `{experienceId, date, guests, name, email, phone, country, acceptTerms}` | anyone |
| GET | `bookings/<ref>/?email=` — also asks Paynow about a pending payment | reference + email |
| POST | `bookings/<ref>/pay/` — `{email, method: ecocash·onemoney·innbucks·card, phone}` | reference + email |
| POST | `bookings/<ref>/cancel/` · `bookings/<ref>/review/` | reference + email |
| POST | `auth/login/` `{username, password, role}` · `auth/logout/` · `auth/register/` | — |
| GET/PATCH | `host/me/` · GET/POST `host/listings/` (send `{text}` alone for a draft) | host |
| GET/PATCH/DELETE | `host/listings/<id>/` · POST `host/listings/<id>/photos/` (multipart `photos`) | host |
| GET | `host/bookings/` · POST `host/bookings/<id>/complete/` · GET `host/earnings/` | host |
| GET | `staff/overview/` · `staff/listings/?status=pending` · `staff/operators/` | staff |
| POST | `staff/listings/<id>/action/` `{action: approve·reject·feature·toggle}` · `staff/operators/<id>/pause/` | staff |

After pulling this, run `python manage.py migrate` once (it adds the sign-in token table). Listing photos are served
from `/media/`; in production make sure your host serves that folder (Django only serves it when `DJANGO_DEBUG=1`).
Tests: `python manage.py test core.tests_mobile`.

---

## Deploying

Set at least `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `SITE_URL`, the Paynow keys and email settings, and `POSTGRES_*` for Postgres. With `DJANGO_DEBUG` off the app enables HTTPS redirects, HSTS, secure cookies and hashed, compressed static files via WhiteNoise.

```bash
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn smart_dzimbabwe.wsgi --workers 3 --bind 0.0.0.0:8000
```
Serve `/media/` (host uploads) from your web server or object storage. Point Paynow's result URL at `https://<your-domain>/api/payments/paynow-webhook/`.

### On Railway (how the live copy runs)

One service, `web`, built from this folder of the repo (root directory `/backend`, redeploys on changes under
`backend/`), with a 500 MB volume at `/data`:

| Setting | Value |
|---|---|
| Build command | `python manage.py collectstatic --noinput` |
| Start command | `sh start.sh` — migrates, runs `prepare_site`, runs the periodic jobs every 10 minutes, starts gunicorn |
| Health check | `/healthz/` |
| `DATABASE_URL` | `sqlite:////data/db.sqlite3` (on the volume). With a paid plan, add Railway Postgres and set `${{Postgres.DATABASE_URL}}` instead |
| `MEDIA_ROOT`, `SERVE_MEDIA` | `/data/media`, `1` — listing photos and voice notes on the volume |
| `DJANGO_ADMIN_USERNAME` / `DJANGO_ADMIN_PASSWORD` | the staff account `prepare_site` creates |
| `SEED_DEMO`, `DEMO_HOST_PASSWORD` | `1` loads the demo hosts once on an empty site; delete `SEED_DEMO` for a real launch |
| Also | `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS` (include `healthcheck.railway.app`), `DJANGO_CSRF_TRUSTED_ORIGINS`, `SITE_URL` |

Without `PAYNOW_INTEGRATION_ID` / `PAYNOW_INTEGRATION_KEY` payments run in mock mode (they approve themselves);
add the keys in Railway's Variables tab to take real money. `GEMINI_API_KEY` turns on the AI listing drafts and
translations (they fall back to simple rules without it).

Fonts, icons, Leaflet and Chart.js are self-hosted under `core/static/core/vendor/` (SIL OFL / MIT), so pages work offline and make no third-party requests apart from map tiles.

## Roadmap
- Certify the EcoCash Open API and enable bulk disbursement for live host payouts.
- USSD menu so hosts without smartphones can see bookings and balances.
- ZiG / ZAR display prices with daily rates.
- Availability calendars per listing, and capacity-aware date suggestions from the decentralization engine.
