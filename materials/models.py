"""
Materials App - Models
=======================
Handles product definitions: Pallets (with barcode tags) and Spaces (2PL).
"""
from django.db import models
from accounts.models import Account, User


class Category(models.Model):
    """Product categories (e.g. Dry Goods, Electronics, Chemicals)."""
    name        = models.CharField(max_length=255)
    slug        = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table            = 'categories'
        verbose_name_plural = 'Categories'
        ordering            = ['name']

    def __str__(self):
        return self.name


class CategoryAttribute(models.Model):
    """
    Custom fields that can be attached to any category.
    Allows unlimited attributes per category (e.g. Weight, Expiry Date).
    """
    class AttrType(models.TextChoices):
        TEXT    = 'text',    'Text'
        NUMBER  = 'number',  'Number'
        DATE    = 'date',    'Date'
        SELECT  = 'select',  'Select (dropdown)'
        BOOLEAN = 'boolean', 'Yes/No'

    category    = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='attributes')
    name        = models.CharField(max_length=100)   # internal key
    label       = models.CharField(max_length=100)   # shown to user
    attr_type   = models.CharField(max_length=20, choices=AttrType.choices, default=AttrType.TEXT)
    options     = models.JSONField(null=True, blank=True)  # list of options for 'select' type
    is_required = models.BooleanField(default=False)
    sort_order  = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = 'category_attributes'
        ordering = ['sort_order']

    def __str__(self):
        return f"{self.category.name} › {self.label}"


class Material(models.Model):
    """
    A product the customer intends to store.
    Can be either a Pallet or a Space unit.

    Pallet: tracked individually with barcodes + up to 6 tags
    Space:  each unit = 25 sqm, customer-controlled (2PL)
    """
    class ProductType(models.TextChoices):
        PALLET = 'Pallet', 'Pallet'
        SPACE  = 'Space',  'Space (2PL)'

    account      = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='materials')
    category     = models.ForeignKey(Category, on_delete=models.PROTECT)
    name         = models.CharField(max_length=255)
    sku          = models.CharField(max_length=100, blank=True)
    product_type = models.CharField(max_length=10, choices=ProductType.choices)
    description  = models.TextField(blank=True)
    is_active    = models.BooleanField(default=True)
    created_by   = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'materials'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.get_product_type_display()})"

    def is_pallet(self):
        return self.product_type == self.ProductType.PALLET

    def is_space(self):
        return self.product_type == self.ProductType.SPACE


class PalletTagDefinition(models.Model):
    """
    Defines up to 6 tags for a pallet material.
    Tag #1 is always mandatory (e.g. Lot Number).
    Tags #2-6 are optional and renamed by the customer.

    Example:
        Tag 1 (mandatory): Lot No
        Tag 2 (optional):  PO Number
        Tag 3 (optional):  Expiry Date
    """
    material     = models.ForeignKey(Material, on_delete=models.CASCADE, related_name='pallet_tags')
    tag_number   = models.PositiveSmallIntegerField()  # 1 to 6
    label        = models.CharField(max_length=100)    # customer-defined name
    is_mandatory = models.BooleanField(default=False)  # only tag #1 is mandatory

    class Meta:
        db_table        = 'pallet_tag_definitions'
        unique_together = [['material', 'tag_number']]
        ordering        = ['tag_number']

    def __str__(self):
        flag = ' *' if self.is_mandatory else ''
        return f"Tag {self.tag_number}: {self.label}{flag}"


class MaterialAttributeValue(models.Model):
    """Stores the actual value for a custom attribute on a specific material."""
    material           = models.ForeignKey(Material, on_delete=models.CASCADE, related_name='attribute_values')
    category_attribute = models.ForeignKey(CategoryAttribute, on_delete=models.CASCADE)
    value              = models.TextField(blank=True)

    class Meta:
        db_table        = 'material_attribute_values'
        unique_together = [['material', 'category_attribute']]

    def __str__(self):
        return f"{self.material.name} › {self.category_attribute.label}: {self.value}"
