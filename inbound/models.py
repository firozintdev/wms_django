"""
Inbound App - Models
=====================
Handles inbound requests and warehouse approval before goods arrive.
"""
from django.db import models
from django.utils import timezone
from accounts.models import Account, User
from materials.models import Material


class InboundRequest(models.Model):
    """
    Customer submits this before sending goods to the warehouse.
    Warehouse reviews and approves/rejects before the truck arrives.
    Some customers have auto-approval enabled.
    """
    class Status(models.TextChoices):
        DRAFT     = 'Draft',     'Draft'
        SUBMITTED = 'Submitted', 'Submitted'
        APPROVED  = 'Approved',  'Approved'
        REJECTED  = 'Rejected',  'Rejected'
        RECEIVED  = 'Received',  'Received'  # after GRN is created

    reference             = models.CharField(max_length=50, unique=True)
    account               = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='inbound_requests')
    created_by            = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_inbounds')
    expected_arrival_date = models.DateField()
    status                = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    notes                 = models.TextField(blank=True)

    # Approval info
    approved_by   = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_inbounds')
    approved_at   = models.DateTimeField(null=True, blank=True)
    auto_approved = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'inbound_requests'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.reference} – {self.account.company_name} [{self.status}]"

    def approve(self, wh_user, auto=False):
        """Mark this inbound request as approved."""
        self.status       = self.Status.APPROVED
        self.approved_by  = wh_user
        self.approved_at  = timezone.now()
        self.auto_approved= auto
        self.save(update_fields=['status', 'approved_by', 'approved_at', 'auto_approved'])

    def reject(self, wh_user):
        self.status      = self.Status.REJECTED
        self.approved_by = wh_user
        self.approved_at = timezone.now()
        self.save(update_fields=['status', 'approved_by', 'approved_at'])

    def is_approved(self):
        return self.status == self.Status.APPROVED


class InboundRequestItem(models.Model):
    """Each material line inside an inbound request."""
    inbound_request = models.ForeignKey(InboundRequest, on_delete=models.CASCADE, related_name='items')
    material        = models.ForeignKey(Material, on_delete=models.PROTECT)
    expected_qty    = models.PositiveIntegerField()
    notes           = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'inbound_request_items'

    def __str__(self):
        return f"{self.material.name} × {self.expected_qty}"
