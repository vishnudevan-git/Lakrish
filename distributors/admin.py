from django.contrib import admin
from .models import Distributor, DistributorProduct, DistributorVariantPrice


@admin.register(Distributor)
class DistributorAdmin(admin.ModelAdmin):
    list_display = ['company_name', 'area', 'status', 'invite_code', 'delivery_charge']
    list_filter = ['status']


@admin.register(DistributorProduct)
class DistributorProductAdmin(admin.ModelAdmin):
    list_display = ['distributor', 'product', 'is_listed', 'margin_percent']


@admin.register(DistributorVariantPrice)
class DistributorVariantPriceAdmin(admin.ModelAdmin):
    list_display = ['distributor', 'variant', 'base_price', 'selling_price', 'is_active']
