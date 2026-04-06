"""
Billing App - Models
=====================
Handles pricing agreements, extra services, service notes, and monthly invoices.
This is the financial engine of the WMS.
"""
from django.db import models
from django.utils import timezone
from accounts.models import Account, User


class PricingAgreement(models.Model):
    """
    Pre-agreed rates between the warehouse and the customer.
    Each customer has their own prices uploaded and agreed in advance.
    Only one agreement can be active per customer at a time.
    """
    account             = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='pricing_agreements')
    reference           = models.CharField(max_length=50, unique=True)  # e.g. PRC-001-2025

    effective_from      = models.DateField()
    effective_to        = models.DateField(null=True, blank=True)

    # Storage rates
    pallet_storage_rate = models.DecimalField(max_digits=10, decimal_places=4, help_text="Rate per pallet per day")
    space_storage_rate  = models.DecimalField(max_digits=10, decimal_places=4, help_text="Rate per sqm per day")

    # Handling fees (applied on each inbound/outbound)
    pallet_inbound_fee  = models.DecimalField(max_digits=10, decimal_places=4, help_text="Fee per pallet received")
    pallet_outbound_fee = models.DecimalField(max_digits=10, decimal_places=4, help_text="Fee per pallet dispatched")

    vat_percentage      = models.DecimalField(max_digits=5, decimal_places=2, default=15.00)
    is_active           = models.BooleanField(default=True)

    # Who created and approved this agreement
    created_by          = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_agreements')
    approved_by         = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_agreements')
    approved_at         = models.DateTimeField(null=True, blank=True)

    # The signed agreement document
    agreement_file      = models.FileField(upload_to='agreements/', null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'pricing_agreements'
        ordering = ['-created_at']

    def __str__(self):
        status = "✓ Active" if self.is_active else "Inactive"
        return f"{self.account.company_name} – {self.reference} [{status}]"

    def activate(self, admin_user):
        """Activate this agreement and deactivate all others for this account."""
        # Deactivate all other agreements for this account
        PricingAgreement.objects.filter(account=self.account).update(is_active=False)
        self.is_active   = True
        self.approved_by = admin_user
        self.approved_at = timezone.now()
        self.save()


class ServicePrice(models.Model):
    """Extra service prices per pricing agreement (e.g. container offload rate)."""
    pricing_agreement = models.ForeignKey(PricingAgreement, on_delete=models.CASCADE, related_name='service_prices')
    service_code      = models.CharField(max_length=50)
    service_name      = models.CharField(max_length=255)
    unit_price        = models.DecimalField(max_digits=10, decimal_places=4)
    unit              = models.CharField(max_length=50, default='per_occurrence')  # per_pallet, per_hour, etc.

    class Meta:
        db_table = 'service_prices'

    def __str__(self):
        return f"{self.service_name} – {self.unit_price} / {self.unit}"


class ExtraService(models.Model):
    """
    Catalog of extra services that WH staff can add to a GRN or Dispatch.
    Examples: Container Offload, Labor Charges, Fumigation, etc.
    """
    code        = models.CharField(max_length=50, unique=True)
    name        = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_active   = models.BooleanField(default=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'extra_services'
        ordering = ['name']

    def __str__(self):
        return self.name


class ServiceCharge(models.Model):
    """
    An extra charge added by WH staff to a specific GRN or Dispatch.
    After each charge is added, the system sends a service note to the customer.
    """
    account       = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='service_charges')
    # Generic FK: can point to Grn or DispatchNote
    content_type  = models.ForeignKey('contenttypes.ContentType', on_delete=models.CASCADE)
    object_id     = models.PositiveIntegerField()

    extra_service = models.ForeignKey(ExtraService, on_delete=models.PROTECT)
    unit_price    = models.DecimalField(max_digits=10, decimal_places=4)
    qty           = models.PositiveIntegerField(default=1)
    total         = models.DecimalField(max_digits=12, decimal_places=4, editable=False)
    notes         = models.TextField(blank=True)
    added_by      = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'service_charges'

    def save(self, *args, **kwargs):
        # Auto-calculate total before saving
        self.total = self.unit_price * self.qty
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.extra_service.name} × {self.qty} = {self.total}"


class ServiceNote(models.Model):
    """
    Automatically generated note sent to customer after each service.
    Types: Receiving (after GRN), Sending (after Dispatch), Extra Service.
    """
    class NoteType(models.TextChoices):
        RECEIVING     = 'Receiving',     'Receiving'
        SENDING       = 'Sending',       'Sending'
        EXTRA_SERVICE = 'Extra Service', 'Extra Service'

    reference    = models.CharField(max_length=50, unique=True)
    account      = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='service_notes')
    content_type = models.ForeignKey('contenttypes.ContentType', on_delete=models.CASCADE)
    object_id    = models.PositiveIntegerField()
    note_type    = models.CharField(max_length=20, choices=NoteType.choices)
    line_items   = models.JSONField(default=list)  # snapshot of charges at time of issue
    total        = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    email_sent   = models.BooleanField(default=False)
    sent_at      = models.DateTimeField(null=True, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'service_notes'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.reference} ({self.note_type})"


class Invoice(models.Model):
    """
    Monthly invoice generated at the end of each month.
    Consolidates: storage charges + inbound handling + outbound handling + extra services.
    VAT is applied on the subtotal.
    """
    class Status(models.TextChoices):
        DRAFT     = 'Draft',     'Draft'
        ISSUED    = 'Issued',    'Issued'
        PAID      = 'Paid',      'Paid'
        OVERDUE   = 'Overdue',   'Overdue'
        CANCELLED = 'Cancelled', 'Cancelled'

    invoice_number = models.CharField(max_length=50, unique=True)
    account        = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='invoices')

    # Billing period
    period_start   = models.DateField()
    period_end     = models.DateField()
    issue_date     = models.DateField()
    due_date       = models.DateField()

    # Totals
    subtotal       = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    vat_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=15.00)
    vat_amount     = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    total          = models.DecimalField(max_digits=12, decimal_places=4, default=0)

    status         = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    paid_at        = models.DateTimeField(null=True, blank=True)
    notes          = models.TextField(blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invoices'
        ordering = ['-period_start']

    def __str__(self):
        return f"{self.invoice_number} – {self.account.company_name} ({self.period_start.strftime('%B %Y')})"


class InvoiceLine(models.Model):
    """
    One line in an invoice. Matches the billing report columns exactly:
    DATE | ITEM CODE | DESCRIPTION | LOT NO | TOTAL PALLETS | DATE IN | DATE OUT
    #DAYS | TOTAL DAYS/PALLETS | RATE | TOTAL | TOTAL VAT
    HANDLING IN | HANDLING OUT | TOTAL HANDLING | T.HANDLING/VAT | TOTAL
    """
    class LineType(models.TextChoices):
        STORAGE_PALLET   = 'storage_pallet',   'Pallet Storage'
        STORAGE_SPACE    = 'storage_space',     'Space Storage'
        INBOUND_HANDLING = 'inbound_handling',  'Inbound Handling'
        OUTBOUND_HANDLING= 'outbound_handling', 'Outbound Handling'
        EXTRA_SERVICE    = 'extra_service',     'Extra Service'

    invoice      = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='lines')

    # Billing report columns
    line_date    = models.DateField(null=True, blank=True)    # DATE column
    delivery_no  = models.CharField(max_length=50, blank=True) # DELIVERY column
    item_code    = models.CharField(max_length=100, blank=True) # ITEM CODE
    description  = models.CharField(max_length=255)            # DESCRIPTION
    lot_no       = models.CharField(max_length=100, blank=True) # LOT NO
    total_pallets= models.IntegerField(default=0)              # TOTAL PALLETS
    date_in      = models.DateField(null=True, blank=True)     # DATE IN
    date_out     = models.DateField(null=True, blank=True)     # DATE OUT
    num_days     = models.IntegerField(default=0)              # #DAYS
    total_days_pallets = models.DecimalField(max_digits=12, decimal_places=4, default=0)  # TOTAL DAYS/PALLETS
    rate         = models.DecimalField(max_digits=10, decimal_places=4, default=0)        # RATE
    total_storage= models.DecimalField(max_digits=12, decimal_places=4, default=0)        # TOTAL
    total_vat    = models.DecimalField(max_digits=12, decimal_places=4, default=0)        # TOTAL VAT
    handling_in  = models.DecimalField(max_digits=12, decimal_places=4, default=0)        # HANDLING IN
    handling_out = models.DecimalField(max_digits=12, decimal_places=4, default=0)        # HANDLING OUT
    total_handling= models.DecimalField(max_digits=12, decimal_places=4, default=0)       # TOTAL HANDLING
    handling_vat = models.DecimalField(max_digits=12, decimal_places=4, default=0)        # T.HANDLING/VAT
    line_total   = models.DecimalField(max_digits=12, decimal_places=4, default=0)        # TOTAL
    remarks      = models.CharField(max_length=255, blank=True)                           # REMARKS
    line_type    = models.CharField(max_length=25, choices=LineType.choices)

    class Meta:
        db_table = 'invoice_lines'
        ordering = ['line_date', 'item_code']

    def __str__(self):
        return f"{self.invoice.invoice_number} – {self.description}"
