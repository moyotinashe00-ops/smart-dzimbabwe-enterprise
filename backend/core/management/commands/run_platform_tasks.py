"""
Background jobs. Run every few minutes from cron or a scheduler:

    */5 * * * *  cd /srv/app && python manage.py run_platform_tasks

- sends host payouts that are due (and retries failed ones with backoff)
- sends queued refunds (and retries failed ones)
- cancels unpaid bookings that have passed the hold time
- once a day (with --daily): applies the decentralization engine's recommended boosts
"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Process due payouts and refunds, expire unpaid bookings; --daily also rebalances ranking boosts."

    def add_arguments(self, parser):
        parser.add_argument("--daily", action="store_true")

    def handle(self, *args, **opts):
        from core.engines.decentralization import DecentralizationEngine
        from core.engines.refunds import expire_unpaid_bookings, run_due_refunds
        from core.engines.splits import PayoutService

        expired = expire_unpaid_bookings()
        paid, waiting = PayoutService().run_due()
        refunds = run_due_refunds()
        msg = f"payouts sent: {paid}, hosts waiting: {waiting}, refunds processed: {refunds}, unpaid bookings expired: {expired}"
        if opts["daily"]:
            msg += f", destinations rebalanced: {DecentralizationEngine().apply_recommended_boosts()}"
        self.stdout.write(self.style.SUCCESS(msg))
