from django.contrib import admin
from .models import Category, CategoryAttribute, Material, PalletTagDefinition, MaterialAttributeValue

class CategoryAttributeInline(admin.TabularInline):
    model = CategoryAttribute
    extra = 1

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug']
    inlines      = [CategoryAttributeInline]
    prepopulated_fields = {'slug': ('name',)}

class PalletTagInline(admin.TabularInline):
    model = PalletTagDefinition
    extra = 0
    max_num = 6

@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display  = ['name', 'account', 'product_type', 'category', 'is_active']
    list_filter   = ['product_type', 'is_active']
    search_fields = ['name', 'sku']
    inlines       = [PalletTagInline]
