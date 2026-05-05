from django.contrib import admin
from .models import Supplier

@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ['company_name', 'category', 'status', 'commission_rate']
    list_filter = ['status', 'category']
