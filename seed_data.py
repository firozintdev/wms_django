"""
Seed Data Script
================
Creates: superuser, WH staff, demo customer account + user,
categories, and extra service catalog.

Run with: python seed_data.py
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'wms.settings')
django.setup()

from accounts.models import Account, User
from materials.models import Category, CategoryAttribute
from billing.models import ExtraService, PricingAgreement
from django.utils import timezone
import datetime

print("🌱 Seeding WMS demo data...\n")

# ── 1. Superuser (Admin) ──────────────────────────────────────
if not User.objects.filter(username='admin').exists():
    admin = User.objects.create_superuser(
        username   = 'admin',
        email      = 'admin@wms.com',
        password   = 'admin123',
        first_name = 'System',
        last_name  = 'Admin',
        is_staff   = True,
    )
    print("✅ Admin user created  → admin / admin123")
else:
    admin = User.objects.get(username='admin')
    print("⚠  Admin already exists")

# ── 2. Warehouse Staff ────────────────────────────────────────
if not User.objects.filter(username='whstaff').exists():
    wh = User.objects.create_user(
        username     = 'whstaff',
        email        = 'wh@wms.com',
        password     = 'staff123',
        first_name   = 'Ahmed',
        last_name    = 'Al-Rashid',
        is_wh_staff  = True,
    )
    print("✅ WH Staff created    → whstaff / staff123")
else:
    print("⚠  WH Staff already exists")

# ── 3. Demo Customer Account ──────────────────────────────────
if not Account.objects.filter(trade_license='TL-2025-001').exists():
    account = Account.objects.create(
        company_name   = 'Gulf Trading Co.',
        account_type   = 'Corporate',
        trade_license  = 'TL-2025-001',
        tax_number     = 'TAX-123456',
        address        = 'Jebel Ali Free Zone, Dubai, UAE',
        contact_person = 'Mohammed Al-Farsi',
        contact_email  = 'mohammed@gulftrade.ae',
        contact_phone  = '+971501234567',
        status         = 'Active',
        approved_by    = admin,
        approved_at    = timezone.now(),
    )

    # Create the main user for this account
    customer = User.objects.create_user(
        username     = 'customer',
        email        = 'mohammed@gulftrade.ae',
        password     = 'customer123',
        first_name   = 'Mohammed',
        last_name    = 'Al-Farsi',
        account      = account,
        is_main_user = True,
        can_manage_products = True,
        can_create_inbound  = True,
        can_create_dispatch = True,
        can_view_billing    = True,
    )
    print("✅ Customer account    → customer / customer123")
    print(f"   Company: {account.company_name}")

    # ── Pricing Agreement ──────────────────────────────────────
    pricing = PricingAgreement.objects.create(
        account             = account,
        reference           = 'PRC-GULF-2025-001',
        effective_from      = datetime.date(2025, 1, 1),
        pallet_storage_rate = '0.5000',   # 0.50 per pallet per day
        space_storage_rate  = '0.0200',   # 0.02 per sqm per day
        pallet_inbound_fee  = '5.0000',   # 5.00 per pallet received
        pallet_outbound_fee = '5.0000',   # 5.00 per pallet dispatched
        vat_percentage      = '15.00',
        is_active           = True,
        created_by          = admin,
        approved_by         = admin,
        approved_at         = timezone.now(),
    )
    print(f"✅ Pricing agreement   → {pricing.reference}")
else:
    print("⚠  Demo customer already exists")
    account = Account.objects.get(trade_license='TL-2025-001')

# ── 4. Categories ─────────────────────────────────────────────
categories = [
    ('Dry Goods',    'dry-goods',    'Non-perishable dry goods'),
    ('Electronics',  'electronics',  'Electronic equipment and components'),
    ('Chemicals',    'chemicals',    'Chemical products and raw materials'),
    ('Food & FMCG',  'food-fmcg',   'Food and fast-moving consumer goods'),
    ('Machinery',    'machinery',    'Industrial machinery and spare parts'),
]

for name, slug, desc in categories:
    cat, created = Category.objects.get_or_create(
        slug        = slug,
        defaults    = {'name': name, 'description': desc}
    )
    if created:
        # Add standard attributes to each category
        CategoryAttribute.objects.create(category=cat, name='weight',    label='Weight (kg)',     attr_type='number', sort_order=1)
        CategoryAttribute.objects.create(category=cat, name='dimensions',label='Dimensions (cm)',  attr_type='text',   sort_order=2)
        CategoryAttribute.objects.create(category=cat, name='origin',    label='Country of Origin',attr_type='text',   sort_order=3)
        print(f"✅ Category: {name}")
    else:
        print(f"⚠  Category already exists: {name}")

# ── 5. Extra Services Catalog ─────────────────────────────────
services = [
    ('CONTAINER_OFFLOAD', 'Container Offload',     'Unloading goods from shipping container'),
    ('LABOR_CHARGE',      'Labor Charges',          'Manual labor for special handling'),
    ('FUMIGATION',        'Fumigation Service',     'Pest control and fumigation'),
    ('REPACKAGING',       'Repackaging',            'Repacking damaged or non-standard goods'),
    ('FORKLIFT',          'Forklift Service',       'Forklift usage for heavy items'),
    ('COLD_STORAGE',      'Cold Storage',           'Temperature-controlled storage'),
    ('DOCUMENTATION',     'Documentation Fee',      'Customs and paperwork processing'),
]

for code, name, desc in services:
    svc, created = ExtraService.objects.get_or_create(
        code     = code,
        defaults = {'name': name, 'description': desc, 'is_active': True}
    )
    if created:
        print(f"✅ Extra service: {name}")
    else:
        print(f"⚠  Service already exists: {name}")

print("\n" + "="*55)
print("🎉 Seed data complete! Login credentials:")
print("="*55)
print("  Admin:    admin    / admin123")
print("  WH Staff: whstaff  / staff123")
print("  Customer: customer / customer123")
print("="*55)
print("\n▶  Run server: python manage.py runserver")
print("▶  Open:       http://127.0.0.1:8000/accounts/login/\n")
