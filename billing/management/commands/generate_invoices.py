"""
Management Command: generate_invoices
======================================
Run manually or schedule to run on the last day of each month.

Usage:
  # Generate for last month (default):
  python manage.py generate_invoices

  # Generate for a specific month:
  python manage.py generate_invoices --month 2025-11
"""
import datetime
from django.core.management.base import BaseCommand
from django.utils import timezone
from accounts.models import Account
from billing.services import BillingService


class Command(BaseCommand):
    help = 'Generate monthly invoices for all active accounts'

    def add_arguments(self, parser):
        # Optional: specify which month to generate for
        parser.add_argument(
            '--month',
            type    = str,
            help    = 'Month in YYYY-MM format (default: last month)',
            default = None,
        )

    def handle(self, *args, **options):
        # Determine billing period
        if options['month']:
            year, month  = map(int, options['month'].split('-'))
        else:
            # Default: last month
            today  = timezone.now().date()
            first  = today.replace(day=1)
            last_m = first - datetime.timedelta(days=1)
            year, month = last_m.year, last_m.month

        period_start = datetime.date(year, month, 1)
        # Last day of the month
        if month == 12:
            period_end = datetime.date(year, 12, 31)
        else:
            period_end = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)

        self.stdout.write(
            self.style.NOTICE(
                f"\n📋 Generating invoices for: {period_start.strftime('%B %Y')}"
                f" ({period_start} → {period_end})\n"
            )
        )

        # Get all active accounts
        accounts   = Account.objects.filter(status='Active')
        service    = BillingService()
        generated  = 0
        skipped    = 0
        errors     = 0

        for account in accounts:
            try:
                invoice = service.generate_monthly_invoice(account, period_start, period_end)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"  ✓ {account.company_name:40s} → {invoice.invoice_number}  (Total: {invoice.total})"
                    )
                )
                generated += 1

            except ValueError as e:
                # e.g. "No active pricing agreement" or "Invoice already exists"
                self.stdout.write(
                    self.style.WARNING(f"  ⚠ {account.company_name}: {e}")
                )
                skipped += 1

            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f"  ✗ {account.company_name}: {e}")
                )
                errors += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"\n✅ Done — Generated: {generated} | Skipped: {skipped} | Errors: {errors}\n"
            )
        )
