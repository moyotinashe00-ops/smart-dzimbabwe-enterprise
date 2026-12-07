# Smart Dzimbabwe

Community tourism for Zimbabwe: a website and backend, and two phone apps.

| Folder | What it is |
|---|---|
| `backend/` | The Django website and API (bookings, Paynow, host payouts, crowd-aware ranking, staff console). See `backend/README.md`. First built in github.com/Chiby77/smart-dzimbabwe-prototype. |
| `traveler_app/` | Flutter app for guests |
| `operator_app/` | Flutter app for hosts and platform staff |

**Live:** website and API at https://smart-dzimbabwe-enterprise.up.railway.app (Railway project `smart-dzimbabwe`;
setup in `backend/README.md`). The apps call its `/api/mobile/v1/`. The latest APKs are on the
[apps-latest release](https://github.com/moyotinashe00-ops/smart-dzimbabwe-enterprise/releases/tag/apps-latest),
also linked from the website at `/apps/`; every push to `main` that changes an app rebuilds them.

## The apps

Two separate Flutter apps that share the website's design: night and msasa
greens, mist background, gold accent and the gold zigzag frieze; Young Serif
for headings and Hanken Grotesk for text. The tokens are copied from the
site's stylesheet into `lib/theme/app_theme.dart` (the same file in both
apps), and the fonts are bundled in `assets/fonts/` so they work offline.

## `traveler_app/`
The public-facing app. **No login, no signup, no account screen anywhere.**
It opens directly on the Explore/listings tab. Four tabs total:

- **Explore** — browse and search experiences (this is the home screen)
- **Trips** — upcoming/past bookings, tap through to a receipt
- **Record** — leave a voice-note review of a past experience
- **Alerts** — booking notifications

The full booking path (pick dates → guest details → pay via EcoCash /
OneMoney / card → confirmation → receipt) collects only per-booking
contact info, never an account.

## `operator_app/`
"Smart Dzimbabwe Partners" — for tour operators and platform admins only.
Opens on a role picker ("Who are you logging in as?"), then:

- **Sign in / Register** (operator business registration flow included)
- **Operator home**: Dashboard, Bookings, Listings (create/edit/publish),
  Earnings, Profile → Settings & Settlements
- **Admin home**: Overview (pending approvals), Booking oversight, all
  Listings, Settlements, Admin profile → National tourism intelligence

## Running either app

```bash
cd traveler_app        # or operator_app
flutter pub get
flutter run
```

Requires a recent stable Flutter (3.22+) for Dart 3 pattern-matching
syntax and the `SliverList.separated` constructor used in a few screens.

## What's mocked vs. what you'll wire up

## Backend

Both apps talk to the Smart Dzimbabwe Django site (the website), through its
app API at `/api/mobile/v1/` (`core/mobile_api.py` in the backend). It reuses
the site's own ranking, Paynow, split, refund and payout code, so a booking
made in the app is the same as one made on the website.

The default address (the live Railway site) is in `lib/services/api_service.dart`.
To use another server, build with:

```bash
flutter build apk --dart-define=API_URL=https://your-server/api/mobile/v1
# local testing on an Android emulator against `python manage.py runserver 0.0.0.0:8000`:
flutter run --dart-define=API_URL=http://10.0.2.2:8000/api/mobile/v1
```

**Traveler app (no account).** Explore and listings come from the site's
ranked results, with photos and crowd levels. Booking creates a real booking,
pays through Paynow (a mobile-money prompt, or the card page), then waits for
the payment to be confirmed and shows the receipt and the money split. Guests
have no account: the app keeps each booking's reference and email on the phone
(Trips), and can cancel with the refund the site's policy allows, or review a
paid trip (verified-stay badge).

**Partner app (hosts and staff).** Sign-in is checked by the backend (wrong
passwords are refused, and hosts can't open the admin side). Hosts sign up,
describe what they offer in their own words to get a draft listing, add
photos, manage listings and bookings, see payouts, and edit their payout
wallet. Staff see platform figures and crowds by destination, approve
listings and pause hosts.

## Building APKs

Every push runs `.github/workflows/apks.yml`: `flutter analyze`, then a
release APK of each app, attached to the run under **Artifacts**.

Nothing in `traveler_app` imports or references anything from
`operator_app`, and vice versa — they're built to ship as two separate
listings on the app stores.
