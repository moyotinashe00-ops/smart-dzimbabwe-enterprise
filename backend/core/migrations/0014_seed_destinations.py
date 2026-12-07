"""Seed Zimbabwe's tourism circuits and link existing operators and bookings."""
import secrets

from django.db import migrations

# daily_capacity = guest visits per day this platform should route to the circuit.
DESTINATIONS = [
    # name, slug, province, tier, lat, lng, capacity, themes, aliases, tagline, image
    ("Victoria Falls", "victoria-falls", "Matabeleland North", "hub", -17.9243, 25.8572, 6,
     "water,wildlife,adventure", "vic falls,victoria falls,mosi-oa-tunya,mosi oa tunya,zambezi",
     "Mosi-oa-Tunya — the smoke that thunders", "core/img/destinations/victoria-falls"),
    ("Hwange", "hwange", "Matabeleland North", "emerging", -18.7300, 26.9500, 3,
     "wildlife,safari,culture", "hwange,dete,main camp", "Elephant country on the Kalahari sands", ""),
    ("Binga", "binga", "Matabeleland North", "remote", -17.6200, 27.3400, 2,
     "water,culture,craft", "binga,tonga,lake kariba south", "BaTonga culture on the Kariba shore", ""),
    ("Kariba", "kariba", "Mashonaland West", "emerging", -16.5167, 28.8000, 3,
     "water,wildlife", "kariba,lake kariba", "Sunsets over the great lake", ""),
    ("Mana Pools", "mana-pools", "Mashonaland West", "remote", -15.7700, 29.3800, 2,
     "wildlife,water,safari", "mana pools,mana", "Walking safaris on the Zambezi floodplain", ""),
    ("Harare", "harare", "Harare Metropolitan", "hub", -17.8292, 31.0522, 5,
     "culture,art,food", "harare,salisbury,borrowdale,mbare", "Galleries, markets and Mbare's beat", "core/img/destinations/harare"),
    ("Great Zimbabwe", "great-zimbabwe", "Masvingo", "emerging", -20.2675, 30.9338, 3,
     "heritage,culture,craft", "great zimbabwe,dzimba dza mabwe,dzimbahwe,great enclosure",
     "Dzimba dza mabwe — houses of stone", "core/img/destinations/great-zimbabwe"),
    ("Masvingo", "masvingo", "Masvingo", "emerging", -20.0744, 30.8328, 2,
     "craft,culture,heritage", "masvingo,mutirikwi,kyle", "Stone carvers and Lake Mutirikwi", "core/img/destinations/stone-sculpture"),
    ("Matobo Hills", "matobo-hills", "Matabeleland South", "emerging", -20.5500, 28.5000, 3,
     "heritage,wildlife,hiking", "matobo,matopos,matopo", "Balancing granite and San rock art", "core/img/destinations/matobo-hills"),
    ("Bulawayo", "bulawayo", "Bulawayo Metropolitan", "emerging", -20.1500, 28.5833, 3,
     "culture,food,heritage", "bulawayo,kontuthu ziyathunqa", "The city of kings and Ndebele kitchens", ""),
    ("Nyanga", "nyanga", "Manicaland", "emerging", -18.2167, 32.7500, 3,
     "highlands,hiking,water", "nyanga,mutarazi,troutbeck,eastern highlands", "Mist, trout streams and Mutarazi's drop", "core/img/destinations/nyanga"),
    ("Chimanimani", "chimanimani", "Manicaland", "remote", -19.8000, 32.8667, 2,
     "highlands,hiking,water", "chimanimani,bridal veil", "Quartzite peaks on the Mozambique border", ""),
    ("Gonarezhou", "gonarezhou", "Masvingo", "remote", -21.5000, 31.8000, 2,
     "wildlife,safari", "gonarezhou,chilojo", "Chilojo's red cliffs and the Runde river", ""),
]


def forwards(apps, schema_editor):
    Destination = apps.get_model("core", "Destination")
    Operator = apps.get_model("core", "Operator")
    Booking = apps.get_model("core", "Booking")

    for (name, slug, province, tier, lat, lng, cap, themes, aliases, tagline, image) in DESTINATIONS:
        Destination.objects.update_or_create(
            slug=slug,
            defaults=dict(name=name, province=province, tier=tier, latitude=lat, longitude=lng,
                          daily_capacity=cap, themes=themes, aliases=aliases, tagline=tagline, image=image,
                          devolution_boost={"hub": 0.9, "emerging": 1.0, "remote": 1.15}[tier]),
        )

    dests = list(Destination.objects.all())
    for op in Operator.objects.filter(destination__isnull=True):
        needle = (op.location or "").strip().lower()
        if len(needle) < 3:
            continue
        for d in dests:
            names = [d.name.lower()] + [a.strip() for a in d.aliases.split(",") if a.strip()]
            if any(n in needle or needle in n for n in names):
                op.destination = d
                op.save(update_fields=["destination"])
                break

    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    for b in Booking.objects.filter(reference__isnull=True):
        b.reference = "SDZ-" + "".join(secrets.choice(alphabet) for _ in range(6))
        b.save(update_fields=["reference"])


class Migration(migrations.Migration):
    dependencies = [("core", "0013_destinations_splits_payouts")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
