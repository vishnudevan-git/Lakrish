from django.db import models
from django.conf import settings
from products.models import Product, ProductVariant


class Order(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('stockist_picked', 'Picked by Stockist from Supplier'),
        ('at_distributor', 'At Distributor'),
        ('out_for_delivery', 'Out for Delivery'),
        ('partially_delivered', 'Partially Delivered'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='orders'
    )
    distributor = models.ForeignKey(
        'distributors.Distributor', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='orders'
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_charge = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    address = models.TextField()
    phone = models.CharField(max_length=15)
    notes = models.TextField(blank=True)
    # 'distributor_stock' = distributor has it ready, 'supplier' = needs to be picked from supplier
    fulfillment_source = models.CharField(
        max_length=20,
        choices=(('supplier', 'From Supplier'), ('distributor_stock', 'From Distributor Stock')),
        default='supplier'
    )
    is_partial_shipment = models.BooleanField(
        default=False,
        help_text='True when only some items were available and shipped immediately.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Order #{self.id} by {self.customer.username}'


class OrderItem(models.Model):
    FULFILLMENT_CHOICES = (
        ('pending', 'Pending'),
        ('shipped', 'Shipped'),
        ('backordered', 'Back-ordered'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    )
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True)
    variant_label = models.CharField(max_length=50, blank=True)
    quantity = models.PositiveIntegerField()
    # Price customer paid (distributor's selling price)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    # Base price (stockist price = supplier price + processing charges)
    base_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    fulfillment_status = models.CharField(
        max_length=15, choices=FULFILLMENT_CHOICES, default='pending',
        help_text='Per-item fulfillment state for partial shipments.'
    )

    def subtotal(self):
        return self.price * self.quantity

    def base_subtotal(self):
        return self.base_price * self.quantity

    def distributor_margin(self):
        return (self.price - self.base_price) * self.quantity


