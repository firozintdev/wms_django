from django.contrib import admin
from .models import DispatchNote, DispatchItem

class DispatchItemInline(admin.TabularInline):
    model = DispatchItem
    extra = 0

@admin.register(DispatchNote)
class DispatchNoteAdmin(admin.ModelAdmin):
    list_display = ['dispatch_number', 'account', 'driver_name', 'status', 'dispatched_at']
    list_filter  = ['status']
    inlines      = [DispatchItemInline]
