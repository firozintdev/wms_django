<<<<<<< HEAD
# wms_django
Warehouse Management System
=======
# WMS — Warehouse Management System
### Built with Django 5 · Bootstrap 5 · SQLite

---

## ⚡ Quick Start

```bash
# 1. Navigate to project folder
cd wms_django

# 2. Install dependencies
pip install django==5.0.6 Pillow python-barcode reportlab

# 3. Run migrations (already done — db.sqlite3 included with demo data)
python manage.py migrate

# 4. Seed demo data (skip if db.sqlite3 already exists)
python seed_data.py

# 5. Start development server
python manage.py runserver

# 6. Open browser
http://127.0.0.1:8000/
```

---

## 🔑 Login Credentials

| Role        | Username   | Password      |
|-------------|------------|---------------|
| Admin       | `admin`    | `admin123`    |
| WH Staff    | `whstaff`  | `staff123`    |
| Customer    | `customer` | `customer123` |

---

## 📦 Module Overview

### Account Registration
- New company registers → status: **Pending**
- Admin approves/rejects from `/accounts/manage/`
- After approval, main user can login and add sub-users

### Sub-User Management (`/accounts/sub-users/`)
- Main user creates sub-users with granular permissions:
  - **Products** — add/edit materials
  - **Inbound** — submit inbound requests
  - **Dispatch** — create dispatch notes
  - **Billing** — view invoices

### Materials (`/materials/`)
- **Pallet** type: up to 6 customer-named tags (Tag 1 is mandatory)
- **Space** type: each unit = 25 sqm (2PL, customer-controlled)
- Linked to categories with unlimited custom attributes

### Pricing Agreements (`/billing/pricing/`)
- Per-customer rates: storage/pallet/day, storage/sqm/day
- Inbound and outbound handling fees per pallet
- VAT percentage per agreement
- Upload signed agreement PDF

### Inbound Requests (`/inbound/`)
- Customer submits before goods arrive
- WH approves/rejects at `/warehouse/inbound-approvals/`
- Accounts with **auto-approval** skip manual review

### GRN — Goods Receipt Note (`/warehouse/grns/`)
- Created when truck arrives at gate
- Records: gate pass, driver, vehicle plate, seal number
- For Pallet type: **one barcode generated per pallet**
- WH assigns bin location to each pallet
- Barcode label sheet: `/warehouse/grns/{id}/barcodes/` (print-ready)

### Dispatch Notes (`/dispatch/`)
- Customer selects pallets to release
- WH confirms → gate pass auto-generated
- Print-ready dispatch note with driver signature lines: `/dispatch/{id}/print/`

### Invoices (`/billing/invoices/`)
- Generated monthly via: `python manage.py generate_invoices`
- Or for specific month: `python manage.py generate_invoices --month 2025-11`
- 19-column billing detail matching your report format:
  `DATE | DELIVERY | ITEM CODE | DESCRIPTION | LOT NO | TOTAL PALLETS | DATE IN | DATE OUT | #DAYS | TOTAL DAYS/PALLETS | RATE | TOTAL | TOTAL VAT | HANDLING IN | HANDLING OUT | TOTAL HANDLING | T.HANDLING/VAT | TOTAL | REMARKS`

---

## 📁 Project Structure

```
wms_django/
├── wms/                    # Django project settings + urls
├── accounts/               # Users, registration, sub-users
├── materials/              # Product definitions (Pallet/Space)
├── inbound/                # Inbound request workflow
├── warehouse/              # GRN, pallets, bin locations
├── dispatch/               # Dispatch notes, gate pass, print
├── billing/                # Pricing, invoices, service notes
│   ├── services.py         # Billing engine (monthly invoice generator)
│   └── management/
│       └── commands/
│           └── generate_invoices.py
├── templates/              # All 28 HTML templates
├── static/                 # CSS, JS assets
├── seed_data.py            # Demo data script
└── README.md
```

---

## 🗓️ Schedule Monthly Invoices

Add to your crontab (runs on the last day of every month at 11 PM):
```bash
0 23 28-31 * * [ "$(date +\%d)" = "$(cal | awk '/^[ 0-9]/{print $NF}' | tail -1)" ] && cd /path/to/wms_django && python manage.py generate_invoices
```

Or use Django's built-in scheduler in `wms/settings.py`.

---

## 🔜 Production Checklist

- [ ] Set `DEBUG = False` in settings.py
- [ ] Change `SECRET_KEY` to a secure random value
- [ ] Configure PostgreSQL instead of SQLite
- [ ] Set up SMTP email backend (replace console backend)
- [ ] Run `python manage.py collectstatic`
- [ ] Use gunicorn + nginx for deployment
>>>>>>> ec4cd5d (First Commit)
