from django.contrib import admin
from .models import PricingAgreement, ServicePrice, ExtraService, ServiceCharge, ServiceNote, Invoice, InvoiceLine

class ServicePriceInline(admin.TabularInline):
    model = ServicePrice
    extra = 1

@admin.register(PricingAgreement)
class PricingAgreementAdmin(admin.ModelAdmin):
    list_display = ['reference', 'account', 'is_active', 'effective_from', 'vat_percentage']
    list_filter  = ['is_active']
    inlines      = [ServicePriceInline]

@admin.register(ExtraService)
class ExtraServiceAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'is_active']

class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0

@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ['invoice_number', 'account', 'period_start', 'period_end', 'total', 'status']
    list_filter  = ['status']
    inlines      = [InvoiceLineInline]
