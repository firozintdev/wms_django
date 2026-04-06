"""
Main URL Configuration
======================
Each app is mounted under its own prefix.
The prefix here + the path in each app's urls.py = the full URL.

Example:
  wms/urls.py  → path('warehouse/', include('warehouse.urls'))
  warehouse/urls.py → path('grns/', ...)
  Full URL = /warehouse/grns/
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.shortcuts import redirect

urlpatterns = [
    # Root → redirect to dashboard
    path('', lambda request: redirect('/dashboard/'), name='root'),

    path('admin/', admin.site.urls),

    # Auth + dashboard (no prefix — these define their own full paths)
    path('accounts/',  include('accounts.urls')),
    path('dashboard/', include('accounts.dashboard_urls')),

    # Customer modules
    path('materials/', include('materials.urls')),
    path('inbound/',   include('inbound.urls')),
    path('dispatch/',  include('dispatch.urls')),

    # Warehouse operations
    path('warehouse/', include('warehouse.urls')),

    # Billing
    path('billing/',   include('billing.urls')),

] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
