from django.contrib import admin
from .models import GRN, GRNItem, Pallet, PalletTagValue, SpaceAllocation

class GRNItemInline(admin.TabularInline):
    model = GRNItem
    extra = 0

@admin.register(GRN)
class GRNAdmin(admin.ModelAdmin):
    list_display = ['grn_number', 'account', 'gate_pass_number', 'status', 'received_at']
    list_filter  = ['status']
    inlines      = [GRNItemInline]

class PalletTagValueInline(admin.TabularInline):
    model = PalletTagValue
    extra = 0

@admin.register(Pallet)
class PalletAdmin(admin.ModelAdmin):
    list_display  = ['barcode', 'account', 'material', 'bin_location', 'status']
    list_filter   = ['status']
    search_fields = ['barcode']
    inlines       = [PalletTagValueInline]
