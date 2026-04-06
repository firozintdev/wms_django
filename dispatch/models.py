"""
Dispatch App - Models
======================
Handles outbound goods: dispatch notes, gate pass, and driver info.
"""
from django.db import models
from django.utils import timezone
from accounts.models import Account, User
from warehouse.models import Pallet, SpaceAllocation


class DispatchNote(models.Model):
    """
    Created by the customer to request releasing their goods.
    After WH confirms, a gate pass is generated and pallets are marked Dispatched.
    The printed note is signed by the driver.
    """
    class Status(models.TextChoices):
        PENDING    = 'Pending',    'Pending'
        APPROVED   = 'Approved',   'Approved'
        DISPATCHED = 'Dispatched', 'Dispatched'

    dispatch_number  = models.CharField(max_length=50, unique=True)
    account          = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='dispatch_notes')
    created_by       = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_dispatches')

    # Driver info (entered by customer)
    driver_name      = models.CharField(max_length=255)
    driver_id_number = models.CharField(max_length=50, blank=True)
    vehicle_plate    = models.CharField(max_length=20)
    destination      = models.CharField(max_length=255, blank=True)

    status           = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING)
    gate_pass_number = models.CharField(max_length=50, blank=True)  # generated after WH confirms
    dispatched_at    = models.DateTimeField(null=True, blank=True)
    notes            = models.TextField(blank=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'dispatch_notes'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.dispatch_number} – {self.account.company_name} [{self.status}]"

    def confirm_dispatch(self):
        """WH confirms: mark as dispatched and generate gate pass."""
        import random, string
        self.status           = self.Status.DISPATCHED
        self.gate_pass_number = 'GP-' + ''.join(random.choices(string.digits, k=8))
        self.dispatched_at    = timezone.now()
        self.save(update_fields=['status', 'gate_pass_number', 'dispatched_at'])

        # Mark all linked pallets as dispatched
        self.items.filter(pallet__isnull=False).select_related('pallet').update(
            # We do this in the view/service to update pallet status individually
        )


class DispatchItem(models.Model):
    """Each pallet or space unit included in a dispatch note."""
    dispatch_note    = models.ForeignKey(DispatchNote, on_delete=models.CASCADE, related_name='items')
    pallet           = models.ForeignKey(Pallet, null=True, blank=True, on_delete=models.SET_NULL)
    space_allocation = models.ForeignKey(SpaceAllocation, null=True, blank=True, on_delete=models.SET_NULL)
    qty              = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = 'dispatch_items'

    def __str__(self):
        if self.pallet:
            return f"Pallet: {self.pallet.barcode}"
        return f"Space: {self.qty} units"
