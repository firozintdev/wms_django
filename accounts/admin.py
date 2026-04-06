from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Account, User, Document

@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display  = ['company_name', 'account_type', 'contact_email', 'status', 'created_at']
    list_filter   = ['status', 'account_type']
    search_fields = ['company_name', 'contact_email', 'trade_license']

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display   = ['username', 'email', 'account', 'is_main_user', 'is_wh_staff']
    list_filter    = ['is_main_user', 'is_wh_staff', 'is_staff']
    fieldsets      = UserAdmin.fieldsets + (
        ('WMS Permissions', {'fields': (
            'account', 'is_main_user', 'is_wh_staff',
            'can_manage_products', 'can_create_inbound',
            'can_create_dispatch', 'can_view_billing'
        )}),
    )
