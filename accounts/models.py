"""
Accounts App - Models
======================
Handles company registration, users, and sub-user permissions.
"""
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone


class Account(models.Model):
    """
    Represents a customer company.
    One account can have many users (main + sub-users).
    """

    # --- Account Type Choices ---
    class Type(models.TextChoices):
        CORPORATE  = 'Corporate',  'Corporate'
        SME        = 'SME',        'SME'
        INDIVIDUAL = 'Individual', 'Individual'

    # --- Account Status Choices ---
    class Status(models.TextChoices):
        PENDING   = 'Pending',   'Pending'
        ACTIVE    = 'Active',    'Active'
        SUSPENDED = 'Suspended', 'Suspended'
        REJECTED  = 'Rejected',  'Rejected'

    # Company details
    company_name  = models.CharField(max_length=255)
    account_type  = models.CharField(max_length=20, choices=Type.choices)
    trade_license = models.CharField(max_length=100, unique=True)
    tax_number    = models.CharField(max_length=50, blank=True)
    address       = models.TextField()

    # Contact info
    contact_person = models.CharField(max_length=255)
    contact_email  = models.EmailField(unique=True)
    contact_phone  = models.CharField(max_length=20)

    # Status
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING  # starts as Pending until admin approves
    )

    # Special flag: if True, inbound requests are auto-approved for this account
    auto_inbound_approval = models.BooleanField(default=False)

    # Approval tracking
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        'accounts.User',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='approved_accounts'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'accounts'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.company_name} [{self.status}]"

    def is_active(self):
        return self.status == self.Status.ACTIVE

    def approve(self, admin_user):
        """Approve this account and record who approved it."""
        self.status      = self.Status.ACTIVE
        self.approved_by = admin_user
        self.approved_at = timezone.now()
        self.save(update_fields=['status', 'approved_by', 'approved_at'])

    def reject(self, admin_user):
        """Reject this account."""
        self.status      = self.Status.REJECTED
        self.approved_by = admin_user
        self.approved_at = timezone.now()
        self.save(update_fields=['status', 'approved_by', 'approved_at'])

    def get_active_pricing(self):
        """Return the current active pricing agreement for this account."""
        return self.pricing_agreements.filter(is_active=True).first()


class User(AbstractUser):
    """
    Custom User model extending Django's built-in AbstractUser.
    Each user belongs to one Account (except warehouse staff/admin).
    """
    account      = models.ForeignKey(
        Account, null=True, blank=True,
        on_delete=models.CASCADE,
        related_name='users'
    )
    is_main_user = models.BooleanField(default=False)   # the account owner
    is_wh_staff  = models.BooleanField(default=False)   # warehouse employee

    # --- Sub-user access permissions ---
    can_manage_products = models.BooleanField(default=False, help_text="Can add/edit materials")
    can_create_inbound  = models.BooleanField(default=False, help_text="Can submit inbound requests")
    can_create_dispatch = models.BooleanField(default=False, help_text="Can create dispatch notes")
    can_view_billing    = models.BooleanField(default=False, help_text="Can view invoices")

    class Meta:
        db_table = 'users'

    def __str__(self):
        role = "WH Staff" if self.is_wh_staff else ("Admin" if self.is_staff else "Customer")
        return f"{self.get_full_name() or self.username} ({role})"

    # --- Permission helpers used in views ---
    def has_product_access(self):
        return self.is_main_user or self.can_manage_products or self.is_wh_staff or self.is_staff

    def has_inbound_access(self):
        return self.is_main_user or self.can_create_inbound or self.is_wh_staff or self.is_staff

    def has_dispatch_access(self):
        return self.is_main_user or self.can_create_dispatch or self.is_wh_staff or self.is_staff

    def has_billing_access(self):
        return self.is_main_user or self.can_view_billing or self.is_staff


class Document(models.Model):
    """
    Stores uploaded files for any object (Account, PricingAgreement, etc.)
    Uses Django's ContentType framework for flexibility.
    """
    from django.contrib.contenttypes.models import ContentType

    content_type  = models.ForeignKey('contenttypes.ContentType', on_delete=models.CASCADE)
    object_id     = models.PositiveIntegerField()

    doc_type      = models.CharField(max_length=50)   # e.g. 'trade_license', 'agreement'
    original_name = models.CharField(max_length=255)
    file          = models.FileField(upload_to='documents/%Y/%m/')
    file_size     = models.PositiveIntegerField(null=True, blank=True)
    uploaded_by   = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    uploaded_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'documents'

    def __str__(self):
        return f"{self.doc_type} – {self.original_name}"
