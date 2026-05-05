from django.contrib import admin
from .models import Payment, Commission

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['order', 'amount', 'payment_method', 'status']

@admin.register(Commission)
class CommissionAdmin(admin.ModelAdmin):
    list_display = ['supplier', 'commission_rate', 'amount']
