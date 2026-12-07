"""
Traffic Decentralization Engine
===============================

Spreads visitor demand from saturated hubs (Victoria Falls, Harare) to
community circuits that have room — without hiding the hubs or sacrificing
relevance. Every number here is explainable to an operator or a ministry
official; there is no opaque model in the loop.

Pipeline
--------
1. **Load** — for each destination, weighted guest-visits from bookings in a
   window around today (30 days back, 60 days forward). Each visit is
   weighted by ``0.5 ** (|days from today| / HALF_LIFE)`` so near-term
   pressure counts most. Dividing by the same decay-weighted capacity gives
   *pressure*: 1.0 means the destination is at its comfortable capacity.
2. **Crowd level** — quiet (<0.35), steady (<0.70), busy (<1.0), saturated.
3. **Spread index** — Gini coefficient of per-destination pressure.
   0 = demand is evenly spread, 1 = all demand sits in one place.
4. **Adaptive boost** — each destination's share of demand is compared to
   its share of capacity; under-served destinations get a boost (max 1.8x),
   over-served ones are damped (min 0.6x). Tier priors nudge remote
   communities up and hubs down.
5. **Ranking** — listings are scored on relevance, Bayesian-smoothed quality,
   dispersal (low pressure + boost) and new-host exposure, then re-ranked
   greedily so one destination cannot monopolise the top of the page.
6. **Alternatives** — when a destination is busy, suggest quieter places
   that share its themes and are close enough to reach.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.utils.translation import gettext as _t, gettext_lazy as _

HALF_LIFE_DAYS = 14
WINDOW_BACK_DAYS = 30
WINDOW_FORWARD_DAYS = 60
ACTIVE_BOOKING_STATUSES = ("pending", "confirmed", "completed")

LEVELS = [
    (0.35, "quiet", _("Quiet")),
    (0.70, "steady", _("Steady")),
    (1.00, "busy", _("Busy")),
    (math.inf, "saturated", _("Very busy")),
]

TIER_PRIOR = {"remote": 0.15, "emerging": 0.0, "hub": -0.10}
BOOST_MIN, BOOST_MAX, BOOST_GAIN = 0.6, 1.8, 0.5

# Bayesian rating prior: a new listing behaves as if it had PRIOR_WEIGHT reviews of PRIOR_MEAN.
PRIOR_MEAN, PRIOR_WEIGHT = 4.0, 5

# "appeal" is social proof (log of confirmed bookings). It pulls towards popular places,
# dispersal pulls away from crowded ones — the balance between them is the policy.
WEIGHTS_WITH_QUERY = {"relevance": 0.45, "quality": 0.20, "dispersal": 0.20, "appeal": 0.08, "exposure": 0.07}
WEIGHTS_BROWSE = {"relevance": 0.00, "quality": 0.32, "dispersal": 0.30, "appeal": 0.22, "exposure": 0.16}
SAME_DESTINATION_PENALTY = 0.12

SYNONYMS = {
    "waterfall": ["fall", "falls", "water"], "falls": ["waterfall", "fall"], "hike": ["hiking", "walk", "trek", "trail"],
    "hiking": ["hike", "walk", "trail"], "walk": ["hike", "walking", "trail"], "safari": ["wildlife", "game", "tracking"],
    "animal": ["wildlife", "safari"], "food": ["cooking", "kitchen", "meal", "dinner"], "cook": ["cooking", "kitchen"],
    "craft": ["artisan", "carving", "weaving", "handmade"], "art": ["artisan", "sculpture", "studio", "rock"],
    "stay": ["homestay", "night", "cottage", "camp"], "sleep": ["homestay", "night", "cottage"],
    "history": ["heritage", "ruin", "rock", "storytelling"], "ruin": ["heritage", "enclosure", "stone"],
    "music": ["mbira", "drum", "dance"], "river": ["zambezi", "water", "canoe"], "lake": ["kariba", "water"],
    "culture": ["cultural", "traditional", "village", "storytelling"],
}

STOPWORDS = {
    "a", "an", "the", "and", "or", "in", "on", "at", "to", "for", "of", "with", "near",
    "me", "my", "i", "want", "looking", "some", "trip", "tour", "zimbabwe", "best",
}


def level_for(pressure: float) -> tuple[str, str]:
    for ceiling, key, label in LEVELS:
        if pressure < ceiling:
            return key, label
    return "saturated", _("Very busy")


def _decay(days: float) -> float:
    return 0.5 ** (abs(days) / HALF_LIFE_DAYS)


def _effective_days() -> float:
    return sum(_decay(d) for d in range(-WINDOW_BACK_DAYS, WINDOW_FORWARD_DAYS + 1))


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def gini(values: list[float]) -> float:
    vals = sorted(v for v in values if v >= 0)
    n = len(vals)
    total = sum(vals)
    if n == 0 or total == 0:
        return 0.0
    cum = sum((i + 1) * v for i, v in enumerate(vals))
    return round((2 * cum) / (n * total) - (n + 1) / n, 4)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z]+", (text or "").lower())
    out = []
    for w in words:
        if w in STOPWORDS or len(w) < 3:
            continue
        out.append(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


@dataclass
class DestinationLoad:
    destination: object
    weighted_visits: float = 0.0
    bookings_30d: int = 0
    pressure: float = 0.0
    level: str = "quiet"
    level_label: str = "Quiet"
    demand_share: float = 0.0
    capacity_share: float = 0.0
    recommended_boost: float = 1.0
    action: str = "hold"
    reason: str = ""
    alternatives: list = field(default_factory=list)
    listing_count: int = 0

    @property
    def pressure_pct(self) -> int:
        return int(round(min(self.pressure, 1.5) * 100))

    @property
    def meter_pct(self) -> int:
        """0-100 for a meter bar; saturation shows as a full bar."""
        return int(round(min(self.pressure, 1.0) * 100))


class DecentralizationEngine:
    def __init__(self, as_of: date | None = None):
        self.as_of = as_of or timezone.localdate()
        self._loads: dict[int, DestinationLoad] | None = None

    # ------------------------------------------------------------------ load
    def loads(self) -> dict[int, DestinationLoad]:
        if self._loads is not None:
            return self._loads

        from core.models import Booking, Destination

        destinations = list(Destination.objects.filter(is_active=True).annotate(
            n_listings=Count("operators__storefronts", filter=Q(operators__storefronts__is_active=True), distinct=True)
        ))
        loads = {d.id: DestinationLoad(destination=d, listing_count=d.n_listings) for d in destinations}

        start = self.as_of - timedelta(days=WINDOW_BACK_DAYS)
        end = self.as_of + timedelta(days=WINDOW_FORWARD_DAYS)
        bookings = (
            Booking.objects.filter(status__in=ACTIVE_BOOKING_STATUSES)
            .filter(
                Q(booking_date__range=(start, end))
                | Q(booking_date__isnull=True, created_at__date__range=(start, end))
            )
            .values("num_people", "booking_date", "created_at", "storefront__operator__destination_id",
                    "operator__destination_id")
        )
        recent_cutoff = self.as_of - timedelta(days=30)
        for b in bookings:
            dest_id = b["storefront__operator__destination_id"] or b["operator__destination_id"]
            if dest_id not in loads:
                continue
            day = b["booking_date"] or b["created_at"].date()
            loads[dest_id].weighted_visits += (b["num_people"] or 1) * _decay((day - self.as_of).days)
            if b["created_at"].date() >= recent_cutoff:
                loads[dest_id].bookings_30d += 1

        eff_days = _effective_days()
        total_visits = sum(l.weighted_visits for l in loads.values())
        total_capacity = sum(max(l.destination.daily_capacity, 1) for l in loads.values()) or 1

        for load in loads.values():
            cap = max(load.destination.daily_capacity, 1)
            load.pressure = load.weighted_visits / (cap * eff_days)
            load.level, load.level_label = level_for(load.pressure)
            load.capacity_share = cap / total_capacity
            load.demand_share = (load.weighted_visits / total_visits) if total_visits else 0.0
            load.recommended_boost = self._recommended_boost(load, has_demand=total_visits > 0)
            load.action, load.reason = self._action(load)

        self._loads = loads
        return loads

    def load_for(self, destination) -> DestinationLoad | None:
        if destination is None:
            return None
        return self.loads().get(destination.id)

    @staticmethod
    def _recommended_boost(load: DestinationLoad, has_demand: bool) -> float:
        prior = TIER_PRIOR.get(load.destination.tier, 0.0)
        if not has_demand or load.capacity_share == 0:
            return round(min(BOOST_MAX, max(BOOST_MIN, 1.0 + prior)), 2)
        gap = (load.capacity_share - load.demand_share) / load.capacity_share
        boost = 1.0 + BOOST_GAIN * gap + prior
        return round(min(BOOST_MAX, max(BOOST_MIN, boost)), 2)

    @staticmethod
    def _action(load: DestinationLoad) -> tuple[str, str]:
        name = load.destination.name
        pct = load.pressure_pct
        if load.level in ("busy", "saturated"):
            return "divert", (
                f"{name} is at {pct}% of comfortable capacity. Show quieter circuits with matching "
                f"themes next to its listings and damp its ranking to {load.recommended_boost}x."
            )
        if load.level == "quiet" and load.demand_share < load.capacity_share:
            return "promote", (
                f"{name} carries {load.demand_share:.0%} of demand but {load.capacity_share:.0%} of capacity. "
                f"Lift its ranking to {load.recommended_boost}x and feature it on the home page."
            )
        return "hold", f"{name} is within a healthy range ({pct}% of capacity). Keep current weighting."

    # --------------------------------------------------------------- summary
    def spread_index(self) -> float:
        return gini([l.pressure for l in self.loads().values()])

    def hub_share(self) -> float:
        loads = self.loads().values()
        total = sum(l.weighted_visits for l in loads)
        if not total:
            return 0.0
        return sum(l.weighted_visits for l in loads if l.destination.tier == "hub") / total

    def report(self) -> list[DestinationLoad]:
        loads = sorted(self.loads().values(), key=lambda l: -l.pressure)
        for l in loads:
            if l.action == "divert":
                l.alternatives = self.alternatives_for(l.destination)
        return loads

    # ---------------------------------------------------------- alternatives
    def alternatives_for(self, destination, limit: int = 3) -> list[dict]:
        if destination is None:
            return []
        loads = self.loads()
        origin = loads.get(destination.id)
        origin_pressure = origin.pressure if origin else 0.0
        themes = set(destination.theme_list)
        out = []
        for load in loads.values():
            d = load.destination
            if d.id == destination.id or load.listing_count == 0:
                continue
            if load.pressure >= max(origin_pressure, 0.35) and load.level != "quiet":
                continue
            other = set(d.theme_list)
            overlap = (len(themes & other) / len(themes | other)) if (themes | other) else 0.0
            dist = haversine_km(destination.latitude, destination.longitude, d.latitude, d.longitude)
            score = 0.5 * overlap + 0.3 * (1 - min(load.pressure, 1.0)) + 0.2 * (1 - min(dist / 800.0, 1.0))
            out.append({
                "destination": d,
                "load": load,
                "distance_km": int(round(dist)),
                "shared_themes": sorted(themes & other),
                "score": round(score, 4),
            })
        out.sort(key=lambda x: -x["score"])
        return out[:limit]

    # ---------------------------------------------------------------- ranking
    def rank(self, storefronts, query: str = "", diversify: bool = True) -> list[dict]:
        """Score and order an iterable/queryset of Storefronts. Returns dicts with explanations."""
        from core.models import Storefront

        if hasattr(storefronts, "annotate"):
            storefronts = storefronts.select_related("operator", "operator__destination").annotate(
                _rating_sum_avg=Avg("reviews__rating", filter=Q(reviews__ai_flagged_spam=False)),
                _rating_n=Count("reviews", filter=Q(reviews__ai_flagged_spam=False), distinct=True),
                _confirmed=Count("bookings", filter=Q(bookings__status__in=("confirmed", "completed")), distinct=True),
            )
        items = list(storefronts)
        if not items:
            return []

        loads = self.loads()
        q_tokens = _tokens(query)
        weights = WEIGHTS_WITH_QUERY if q_tokens else WEIGHTS_BROWSE
        now = timezone.now()

        scored = []
        for sf in items:
            dest = sf.operator.destination if sf.operator_id else None
            load = loads.get(dest.id) if dest else None

            relevance = self._relevance(sf, dest, q_tokens) if q_tokens else 0.5

            n = getattr(sf, "_rating_n", None)
            avg = getattr(sf, "_rating_sum_avg", None)
            if n is None:
                n, avg = sf.review_count, sf.average_rating
            bayes = (PRIOR_WEIGHT * PRIOR_MEAN + (avg or 0) * n) / (PRIOR_WEIGHT + n)
            quality = (bayes - 1) / 4

            pressure = load.pressure if load else 0.5
            boost = load.recommended_boost if load else (sf.operator.devolution_boost or 1.0)
            dispersal = 0.6 * (1 - min(pressure, 1.5) / 1.5) + 0.4 * ((boost - BOOST_MIN) / (BOOST_MAX - BOOST_MIN))

            confirmed = getattr(sf, "_confirmed", None)
            if confirmed is None:
                confirmed = sf.bookings.filter(status__in=("confirmed", "completed")).count()
            age_days = max((now - sf.created_at).days, 0) if sf.created_at else 0
            exposure = 0.5 / (1 + confirmed / 3) + 0.5 * math.exp(-age_days / 90)
            appeal = min(math.log1p(confirmed) / math.log1p(60), 1.0)

            components = {
                "relevance": round(relevance, 3),
                "quality": round(quality, 3),
                "dispersal": round(dispersal, 3),
                "appeal": round(appeal, 3),
                "exposure": round(exposure, 3),
            }
            score = sum(weights[k] * v for k, v in components.items())
            if q_tokens and relevance < 0.15:
                score *= 0.35  # don't let dispersal float unrelated listings above real matches
            scored.append({
                "storefront": sf,
                "destination": dest,
                "load": load,
                "score": round(score, 4),
                "components": components,
                "reasons": self._reasons(components, load, confirmed),
            })

        scored.sort(key=lambda x: -x["score"])
        if diversify:
            scored = self._diversify(scored)
        for i, item in enumerate(scored, start=1):
            item["position"] = i
        return scored

    @staticmethod
    def _relevance(sf, dest, q_tokens) -> float:
        fields = [
            (3.0, sf.title),
            (2.0, sf.get_service_type_display()),
            (3.0, " ".join([dest.name, dest.aliases, dest.themes, dest.province]) if dest else sf.operator.location),
            (1.5, sf.highlights),
            (1.0, sf.description),
            (1.0, sf.operator.full_name),
        ]
        field_tokens = [(w, set(_tokens(text))) for w, text in fields]

        def hit(tok, toks):
            return tok in toks or any(t.startswith(tok) or tok.startswith(t) for t in toks if len(t) > 3)

        total = 0.0
        for tok in q_tokens:
            best = 0.0
            for w, toks in field_tokens:
                if hit(tok, toks):
                    best = max(best, w)
                elif any(hit(syn, toks) for syn in SYNONYMS.get(tok, [])):
                    best = max(best, w * 0.8)
            total += best / 3.0
        return min(total / len(q_tokens), 1.0)

    @staticmethod
    def _reasons(components, load, confirmed) -> list[str]:
        reasons = []
        if load is not None and load.level == "quiet":
            reasons.append(_t("Quiet right now in %(place)s") % {"place": load.destination.name})
        elif load is not None and load.level in ("busy", "saturated"):
            reasons.append(_t("%(place)s is busy — book early") % {"place": load.destination.name})
        if components["quality"] >= 0.8:
            reasons.append(_t("Consistently well reviewed"))
        if confirmed < 3:
            reasons.append(_t("New host on the platform"))
        if components["relevance"] >= 0.6:
            reasons.append(_t("Close match for your search"))
        return reasons[:2]

    @staticmethod
    def _diversify(scored: list[dict]) -> list[dict]:
        remaining = scored[:]
        result, seen = [], {}
        while remaining:
            best_i, best_val = 0, -math.inf
            for i, item in enumerate(remaining):
                key = item["destination"].id if item["destination"] else None
                val = item["score"] - SAME_DESTINATION_PENALTY * seen.get(key, 0)
                if val > best_val:
                    best_i, best_val = i, val
            chosen = remaining.pop(best_i)
            key = chosen["destination"].id if chosen["destination"] else None
            seen[key] = seen.get(key, 0) + 1
            result.append(chosen)
        return result

    # ------------------------------------------------------------- write path
    def apply_recommended_boosts(self) -> int:
        """Persist recommended boosts on destinations and their operators. Returns destinations updated."""
        from core.models import Destination, Operator

        updated = 0
        for load in self.loads().values():
            dest = load.destination
            if abs(dest.devolution_boost - load.recommended_boost) > 0.005:
                Destination.objects.filter(pk=dest.pk).update(devolution_boost=load.recommended_boost)
                updated += 1
            Operator.objects.filter(destination=dest).update(devolution_boost=load.recommended_boost)
        return updated
