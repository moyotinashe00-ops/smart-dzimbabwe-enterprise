"""Create the platform settings row from the env-based split policy so nothing changes on upgrade."""
from decimal import Decimal

from django.conf import settings
from django.db import migrations


def forwards(apps, schema_editor):
    PlatformSettings = apps.get_model("core", "PlatformSettings")
    pol = getattr(settings, "SPLIT_POLICY", {}) or {}
    com = pol.get("commission", {})
    PlatformSettings.objects.get_or_create(pk=1, defaults=dict(
        commission_hub=Decimal(com.get("hub", "0.08")),
        commission_emerging=Decimal(com.get("emerging", "0.065")),
        commission_remote=Decimal(com.get("remote", "0.05")),
        commission_default=Decimal(com.get("default", "0.08")),
        community_levy=Decimal(pol.get("community_levy", "0.02")),
        min_payout=Decimal(pol.get("min_payout", "1.00")),
    ))


class Migration(migrations.Migration):
    dependencies = [("core", "0015_settings_refunds_availability")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
