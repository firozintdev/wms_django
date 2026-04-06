from django.contrib import admin
from .models import InboundRequest, InboundRequestItem

class ItemInline(admin.TabularInline):
    model = InboundRequestItem
    extra = 0

@admin.register(InboundRequest)
class InboundRequestAdmin(admin.ModelAdmin):
    list_display = ['reference', 'account', 'status', 'expected_arrival_date']
    list_filter  = ['status']
    inlines      = [ItemInline]
