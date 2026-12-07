"""
Run on every start of a hosted copy (see railway.json), after `migrate`. Safe to repeat:

- makes sure a staff account exists, from DJANGO_ADMIN_USERNAME / DJANGO_ADMIN_PASSWORD
  (created once; an existing account's password is never changed here), and
- when SEED_DEMO=1 and the site has no hosts yet, loads the demo hosts, listings and bookings
  once. It never runs on a site that already has hosts, so real data is never replaced.
  DEMO_HOST_PASSWORD sets the demo hosts' password.
"""
import os

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand


def _on(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


class Command(BaseCommand):
    help = "Create the staff account and, on an empty site, the demo data (both from environment variables)."

    def handle(self, *args, **opts):
        from core.models import Operator

        username = os.environ.get("DJANGO_ADMIN_USERNAME", "").strip()
        password = os.environ.get("DJANGO_ADMIN_PASSWORD", "")

        if _on("SEED_DEMO") and not Operator.objects.exists():
            if not password:
                self.stderr.write("SEED_DEMO is on but DJANGO_ADMIN_PASSWORD is empty: demo data not loaded.")
            else:
                call_command(
                    "seed_demo",
                    admin_password=password,
                    host_password=os.environ.get("DEMO_HOST_PASSWORD") or None,
                    stdout=self.stdout,
                )
                if username and username != "admin":
                    User.objects.filter(username="admin").update(username=username)
                self.stdout.write(self.style.SUCCESS("[prepare_site] demo data loaded"))

        if username and password and not User.objects.filter(username=username).exists():
            User.objects.create_superuser(username=username, password=password,
                                          email=os.environ.get("DJANGO_ADMIN_EMAIL", ""))
            self.stdout.write(self.style.SUCCESS(f"[prepare_site] staff account '{username}' created"))
        elif not User.objects.filter(is_staff=True).exists():
            self.stderr.write("[prepare_site] no staff account: set DJANGO_ADMIN_USERNAME and DJANGO_ADMIN_PASSWORD.")
        self.stdout.write("[prepare_site] ready")
