"""
Billing Service
================
Core billing engine that generates monthly invoices.
Consolidates: pallet storage + space storage + inbound handling +
outbound handling + extra services. Applies VAT from pricing agreement.

Matches the exact billing report format from the uploaded spreadsheet:
DATE | DELIVERY | ITEM CODE | DESCRIPTION | LOT NO | TOTAL PALLETS |
DATE IN | DATE OUT | #DAYS | TOTAL DAYS/PALLETS | RATE | TOTAL | TOTAL VAT |
HANDLING IN | HANDLING OUT | TOTAL HANDLING | T.HANDLING/VAT | TOTAL | REMARKS
"""
from decimal import Decimal
from django.utils import timezone
from django.db import transaction
from .models import Invoice, InvoiceLine, PricingAgreement
from accounts.models import Account
from warehouse.models import Pallet, SpaceAllocation, GRN, GRNItem
from dispatch.models import DispatchNote, DispatchItem
import datetime


class BillingService:

    def generate_monthly_invoice(self, account: Account, period_start: datetime.date, period_end: datetime.date) -> Invoice:
        """
        Generate a full monthly invoice for one account.
        Called by the management command at end of each month.
        """
        # Get the active pricing agreement for this account
        pricing = account.get_active_pricing()
        if not pricing:
            raise ValueError(f"No active pricing agreement for account: {account.company_name}")

        # Check if invoice already exists for this period
        existing = Invoice.objects.filter(
            account      = account,
            period_start = period_start,
            period_end   = period_end,
        ).first()
        if existing:
            raise ValueError(f"Invoice already exists for this period: {existing.invoice_number}")

        with transaction.atomic():
            # Create the invoice header
            invoice = Invoice.objects.create(
                invoice_number = self._generate_invoice_number(),
                account        = account,
                period_start   = period_start,
                period_end     = period_end,
                issue_date     = timezone.now().date(),
                due_date       = timezone.now().date() + datetime.timedelta(days=30),
                vat_percentage = pricing.vat_percentage,
                status         = 'Draft',
            )

            subtotal = Decimal('0.0000')

            # 1. Pallet storage charges
            subtotal += self._add_pallet_storage_lines(invoice, account, pricing, period_start, period_end)

            # 2. Space storage charges
            subtotal += self._add_space_storage_lines(invoice, account, pricing, period_start, period_end)

            # 3. Inbound handling fees
            subtotal += self._add_inbound_handling_lines(invoice, account, pricing, period_start, period_end)

            # 4. Outbound handling fees
            subtotal += self._add_outbound_handling_lines(invoice, account, pricing, period_start, period_end)

            # 5. Extra service charges
            subtotal += self._add_extra_service_lines(invoice, account, period_start, period_end)

            # Calculate VAT and totals
            vat_amount = (subtotal * pricing.vat_percentage / 100).quantize(Decimal('0.0001'))
            total      = subtotal + vat_amount

            # Update invoice totals and mark as Issued
            invoice.subtotal   = subtotal
            invoice.vat_amount = vat_amount
            invoice.total      = total
            invoice.status     = 'Issued'
            invoice.save(update_fields=['subtotal', 'vat_amount', 'total', 'status'])

        return invoice

    # ──────────────────────────────────────────────────────────
    # PRIVATE HELPERS
    # ──────────────────────────────────────────────────────────

    def _add_pallet_storage_lines(self, invoice, account, pricing, period_start, period_end):
        """
        For each pallet received during or before this period:
        - Calculate days stored within this billing period
        - Create one invoice line per pallet (grouped by GRN item for readability)
        - Matches columns: DATE IN, DATE OUT, #DAYS, TOTAL DAYS/PALLETS, RATE, TOTAL, TOTAL VAT
        """
        total_amount = Decimal('0.0000')
        vat_rate     = pricing.vat_percentage / 100
        rate         = pricing.pallet_storage_rate

        # Get all GRN items for pallets belonging to this account in the period
        grn_items = GRNItem.objects.filter(
            grn__account     = account,
            grn__status      = 'Completed',
            grn__received_at__date__lte = period_end,    # received before or during period
            material__product_type = 'Pallet',
        ).select_related('grn', 'material').prefetch_related('pallets')

        for grn_item in grn_items:
            grn = grn_item.grn

            # Date IN: when pallet was received (clamped to period start)
            date_in  = grn.received_at.date()
            date_in_clamped = max(date_in, period_start)

            if date_in_clamped > period_end:
                continue  # pallet not yet in stock during this period

            pallets_in_period = []

            for pallet in grn_item.pallets.all():
                if pallet.status == 'Dispatched':
                    # Find when it was dispatched
                    dispatch_item = DispatchItem.objects.filter(
                        pallet=pallet,
                        dispatch_note__status='Dispatched',
                    ).select_related('dispatch_note').first()

                    if dispatch_item and dispatch_item.dispatch_note.dispatched_at:
                        date_out = dispatch_item.dispatch_note.dispatched_at.date()
                        # Clamp to period
                        date_out_clamped = min(date_out, period_end)
                        if date_out_clamped < period_start:
                            continue  # dispatched before this period
                    else:
                        date_out_clamped = period_end
                else:
                    date_out_clamped = period_end

                num_days = (date_out_clamped - date_in_clamped).days + 1
                pallets_in_period.append({
                    'pallet':    pallet,
                    'date_in':   date_in_clamped,
                    'date_out':  date_out_clamped,
                    'num_days':  num_days,
                })

            if not pallets_in_period:
                continue

            # Group into one invoice line per GRN item
            pallet_count    = len(pallets_in_period)
            avg_days        = sum(p['num_days'] for p in pallets_in_period) / pallet_count
            total_days_pallets = sum(p['num_days'] for p in pallets_in_period)
            storage_amount  = rate * Decimal(str(total_days_pallets))
            vat_amount      = (storage_amount * vat_rate).quantize(Decimal('0.0001'))

            # Get lot number from the first tag value (Tag 1 = mandatory lot/batch tag)
            lot_no = ''
            first_pallet = pallets_in_period[0]['pallet']
            first_tag = first_pallet.tag_values.select_related('tag_definition').first()
            if first_tag:
                lot_no = first_tag.value

            # Handling fees for this GRN item
            handling_in  = pricing.pallet_inbound_fee * pallet_count

            line = InvoiceLine.objects.create(
                invoice      = invoice,
                line_date    = grn.received_at.date(),
                delivery_no  = str(grn_item.grn.id),
                item_code    = grn_item.material.sku or grn_item.material.name[:20],
                description  = grn_item.material.name,
                lot_no       = lot_no,
                total_pallets= pallet_count,
                date_in      = pallets_in_period[0]['date_in'],
                date_out     = pallets_in_period[-1]['date_out'],
                num_days     = int(avg_days),
                total_days_pallets = Decimal(str(total_days_pallets)),
                rate         = rate,
                total_storage= storage_amount,
                total_vat    = vat_amount,
                handling_in  = handling_in,
                handling_out = Decimal('0.0000'),  # outbound handled separately
                total_handling = handling_in,
                handling_vat = (handling_in * vat_rate).quantize(Decimal('0.0001')),
                line_total   = storage_amount + vat_amount + handling_in + (handling_in * vat_rate),
                line_type    = 'storage_pallet',
            )

            total_amount += line.line_total

        return total_amount

    def _add_space_storage_lines(self, invoice, account, pricing, period_start, period_end):
        """Space storage: qty × 25 sqm × rate × days."""
        total_amount = Decimal('0.0000')
        vat_rate     = pricing.vat_percentage / 100
        rate         = pricing.space_storage_rate

        allocations = SpaceAllocation.objects.filter(
            account    = account,
            status     = 'Active',
            created_at__date__lte = period_end,
        )

        for alloc in allocations:
            date_in  = max(alloc.created_at.date(), period_start)
            date_out = period_end
            num_days = (date_out - date_in).days + 1
            sqm      = alloc.total_sqm

            storage_amount = rate * sqm * num_days
            vat_amount     = (storage_amount * vat_rate).quantize(Decimal('0.0001'))

            line = InvoiceLine.objects.create(
                invoice       = invoice,
                line_date     = alloc.created_at.date(),
                item_code     = alloc.material.sku or alloc.material.name[:20],
                description   = f"Space Storage – {alloc.material.name}",
                total_pallets = 0,
                date_in       = date_in,
                date_out      = date_out,
                num_days      = num_days,
                total_days_pallets = Decimal(str(sqm)) * num_days,
                rate          = rate,
                total_storage = storage_amount,
                total_vat     = vat_amount,
                handling_in   = Decimal('0.0000'),
                handling_out  = Decimal('0.0000'),
                total_handling= Decimal('0.0000'),
                handling_vat  = Decimal('0.0000'),
                line_total    = storage_amount + vat_amount,
                line_type     = 'storage_space',
                remarks       = f"{alloc.qty} units × {sqm} sqm",
            )
            total_amount += line.line_total

        return total_amount

    def _add_inbound_handling_lines(self, invoice, account, pricing, period_start, period_end):
        """Inbound handling fees for pallets received in this period."""
        # Already included per-pallet in _add_pallet_storage_lines to match report format
        # Return 0 to avoid double-counting
        return Decimal('0.0000')

    def _add_outbound_handling_lines(self, invoice, account, pricing, period_start, period_end):
        """Outbound handling fees for pallets dispatched in this period."""
        total_amount = Decimal('0.0000')
        vat_rate     = pricing.vat_percentage / 100

        dispatches = DispatchNote.objects.filter(
            account       = account,
            status        = 'Dispatched',
            dispatched_at__date__gte = period_start,
            dispatched_at__date__lte = period_end,
        ).prefetch_related('items')

        for dispatch in dispatches:
            pallet_count = dispatch.items.filter(pallet__isnull=False).count()
            if pallet_count == 0:
                continue

            handling_out = pricing.pallet_outbound_fee * pallet_count
            vat_amount   = (handling_out * vat_rate).quantize(Decimal('0.0001'))

            line = InvoiceLine.objects.create(
                invoice       = invoice,
                line_date     = dispatch.dispatched_at.date(),
                delivery_no   = dispatch.dispatch_number,
                description   = f"Outbound Handling – {dispatch.dispatch_number}",
                total_pallets = pallet_count,
                date_out      = dispatch.dispatched_at.date(),
                handling_in   = Decimal('0.0000'),
                handling_out  = handling_out,
                total_handling= handling_out,
                handling_vat  = vat_amount,
                line_total    = handling_out + vat_amount,
                rate          = pricing.pallet_outbound_fee,
                line_type     = 'outbound_handling',
            )
            total_amount += line.line_total

        return total_amount

    def _add_extra_service_lines(self, invoice, account, period_start, period_end):
        """Extra services (container offload, labor, etc.) added by WH staff."""
        from billing.models import ServiceCharge
        total_amount = Decimal('0.0000')

        charges = ServiceCharge.objects.filter(
            account    = account,
            created_at__date__gte = period_start,
            created_at__date__lte = period_end,
        ).select_related('extra_service')

        for charge in charges:
            line = InvoiceLine.objects.create(
                invoice     = invoice,
                line_date   = charge.created_at.date(),
                description = f"Extra Service – {charge.extra_service.name}",
                rate        = charge.unit_price,
                total_storage = charge.total,
                line_total  = charge.total,
                line_type   = 'extra_service',
                remarks     = charge.notes,
            )
            total_amount += line.line_total

        return total_amount

    def _generate_invoice_number(self):
        """Generate invoice number: INV-{YEAR}-{SEQUENCE}"""
        from django.utils import timezone as tz
        year  = tz.now().year
        count = Invoice.objects.filter(created_at__year=year).count() + 1
        return f"INV-{year}-{str(count).zfill(5)}"
