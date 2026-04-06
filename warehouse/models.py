"""
Warehouse App - Models
=======================
GRN (Goods Receipt Note), individual pallets with barcodes, and space allocations.
"""
import uuid
from django.db import models
from django.utils import timezone
from accounts.models import Account, User
from materials.models import Material, PalletTagDefinition
from inbound.models import InboundRequest


class GRN(models.Model):
    """
    Goods Receipt Note - created when goods physically arrive at the warehouse.
    Records exactly what was received, condition, driver info, and gate pass.
    """
    class Status(models.TextChoices):
        DRAFT     = 'Draft',     'Draft'
        COMPLETED = 'Completed', 'Completed'

    grn_number         = models.CharField(max_length=50, unique=True)
    inbound_request    = models.OneToOneField(InboundRequest, on_delete=models.PROTECT, related_name='grn')
    account            = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='grns')
    created_by         = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_grns')

    # Vehicle & gate info (entered by customer)
    gate_pass_number   = models.CharField(max_length=50)
    driver_name        = models.CharField(max_length=255)
    driver_id_number   = models.CharField(max_length=50, blank=True)
    vehicle_plate      = models.CharField(max_length=20)
    seal_number        = models.CharField(max_length=50, blank=True)

    status             = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    remarks            = models.TextField(blank=True)
    received_at        = models.DateTimeField(null=True, blank=True)
    created_at         = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'grns'
        ordering = ['-created_at']
        verbose_name = 'GRN'
        verbose_name_plural = 'GRNs'

    def __str__(self):
        return f"{self.grn_number} – {self.account.company_name}"

    def complete(self):
        """Mark GRN as completed and record received timestamp."""
        self.status      = self.Status.COMPLETED
        self.received_at = timezone.now()
        self.save(update_fields=['status', 'received_at'])


class GRNItem(models.Model):
    """Each material line inside a GRN - what was actually received."""
    class Condition(models.TextChoices):
        GOOD    = 'Good',    'Good'
        DAMAGED = 'Damaged', 'Damaged'
        PARTIAL = 'Partial', 'Partial'

    grn          = models.ForeignKey(GRN, on_delete=models.CASCADE, related_name='items')
    material     = models.ForeignKey(Material, on_delete=models.PROTECT)
    received_qty = models.PositiveIntegerField()
    condition    = models.CharField(max_length=10, choices=Condition.choices, default=Condition.GOOD)
    notes        = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'grn_items'

    def __str__(self):
        return f"{self.material.name} × {self.received_qty} [{self.condition}]"


class Pallet(models.Model):
    """
    Each individual pallet received. Gets a unique barcode.
    Tracked from arrival (In Stock) → dispatch (Dispatched).
    WH staff can assign a bin location to each pallet.
    """
    class Status(models.TextChoices):
        IN_STOCK   = 'In Stock',   'In Stock'
        DISPATCHED = 'Dispatched', 'Dispatched'
        RESERVED   = 'Reserved',   'Reserved'

    barcode      = models.CharField(max_length=50, unique=True)
    grn_item     = models.ForeignKey(GRNItem, on_delete=models.CASCADE, related_name='pallets')
    material     = models.ForeignKey(Material, on_delete=models.PROTECT)
    account      = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='pallets')
    bin_location = models.CharField(max_length=50, blank=True)  # assigned by WH staff
    status       = models.CharField(max_length=15, choices=Status.choices, default=Status.IN_STOCK)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'pallets'
        ordering = ['-created_at']
        indexes  = [models.Index(fields=['account', 'status'])]

    def __str__(self):
        return f"{self.barcode} [{self.status}]"

    def is_in_stock(self):
        return self.status == self.Status.IN_STOCK

    @staticmethod
    def generate_barcode(account_id):
        """Generate a unique barcode: WH-{account_id}-{random}"""
        import random, string
        random_part = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        return f"WH-{account_id:05d}-{random_part}"


class PalletTagValue(models.Model):
    """
    The actual values for each tag on a specific pallet.
    E.g. Pallet #WH-00001-ABCD1234 → Tag 1 (Lot No): LOT-250826FID01
    """
    pallet          = models.ForeignKey(Pallet, on_delete=models.CASCADE, related_name='tag_values')
    tag_definition  = models.ForeignKey(PalletTagDefinition, on_delete=models.CASCADE)
    value           = models.CharField(max_length=255)

    class Meta:
        db_table        = 'pallet_tag_values'
        unique_together = [['pallet', 'tag_definition']]

    def __str__(self):
        return f"{self.pallet.barcode} › {self.tag_definition.label}: {self.value}"


class SpaceAllocation(models.Model):
    """
    For Space-type products (2PL).
    Customer controls this space. Each unit = 25 sqm.
    No individual tracking — just qty and total area.
    """
    class Status(models.TextChoices):
        ACTIVE   = 'Active',   'Active'
        RELEASED = 'Released', 'Released'

    account      = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='space_allocations')
    material     = models.ForeignKey(Material, on_delete=models.PROTECT)
    grn_item     = models.ForeignKey(GRNItem, on_delete=models.CASCADE, related_name='space_allocation')
    qty          = models.PositiveIntegerField()    # number of space units
    total_sqm    = models.DecimalField(max_digits=10, decimal_places=2, editable=False)  # qty × 25
    status       = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'space_allocations'

    def save(self, *args, **kwargs):
        # Auto-calculate total sqm before saving
        self.total_sqm = self.qty * 25
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.account.company_name} – {self.qty} units ({self.total_sqm} sqm)"
