from django.db import models
from orders.models import Order, OrderItem
from suppliers.models import Supplier


class CommissionRule(models.Model):
    """
    Flexible commission system. Rules are evaluated in priority order:
      1. product_variant  (most specific)
      2. product
      3. supplier
      4. overall (global fallback)
    """
    TYPE_CHOICES = (
        ('overall', 'Overall (Global Default)'),
        ('supplier', 'Supplier-wise'),
        ('product', 'Product-wise (flat %)'),
        ('product_price', 'Product-wise by Price (₹ amount)'),
        ('product_weight', 'Product-wise by Weight/Volume (₹ per unit)'),
    )
    rule_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    supplier = models.ForeignKey(
        Supplier, on_delete=models.CASCADE, null=True, blank=True, related_name='commission_rules'
    )
    product = models.ForeignKey(
        'products.Product', on_delete=models.CASCADE, null=True, blank=True, related_name='commission_rules'
    )
    # For percentage-based rules
    rate = models.DecimalField(max_digits=5, decimal_places=2, default=0,
                               help_text='Commission % (used for overall, supplier, product types)')
    # For fixed-amount rules
    fixed_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0,
                                       help_text='Fixed ₹ amount (used for product_price / product_weight types)')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['rule_type']

    def __str__(self):
        if self.rule_type == 'overall':
            return f'Overall — {self.rate}%'
        if self.rule_type == 'supplier' and self.supplier:
            return f'Supplier: {self.supplier.company_name} — {self.rate}%'
        if self.rule_type == 'product' and self.product:
            return f'Product: {self.product.name} — {self.rate}%'
        if self.rule_type == 'product_price' and self.product:
            return f'Product Price: {self.product.name} — ₹{self.fixed_amount}'
        if self.rule_type == 'product_weight' and self.product:
            return f'Product Weight: {self.product.name} — ₹{self.fixed_amount}/unit'
        return f'{self.get_rule_type_display()}'


def resolve_commission(product, supplier, selling_price):
    """
    Returns (rate_percent, fixed_amount, rule_type_used).
    Priority: product > supplier > overall
    """
    # 1. Product-specific rule
    rule = CommissionRule.objects.filter(
        is_active=True, product=product,
        rule_type__in=['product', 'product_price', 'product_weight']
    ).first()
    if rule:
        if rule.rule_type == 'product':
            return rule.rate, None, rule.rule_type
        return None, rule.fixed_amount, rule.rule_type

    # 2. Supplier-specific rule
    rule = CommissionRule.objects.filter(
        is_active=True, supplier=supplier, rule_type='supplier'
    ).first()
    if rule:
        return rule.rate, None, 'supplier'

    # 3. Overall global rule
    rule = CommissionRule.objects.filter(is_active=True, rule_type='overall').first()
    if rule:
        return rule.rate, None, 'overall'

    # 4. Fallback to supplier's legacy commission_rate field
    return supplier.commission_rate, None, 'supplier_default'


class Payment(models.Model):
    METHOD_CHOICES = (
        ('cod', 'Cash on Delivery'),
        ('upi', 'UPI'),
        ('card', 'Card'),
    )
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    )
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='payment')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cod')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Payment for Order #{self.order.id}'


class Commission(models.Model):
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name='commissions')
    order_item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name='commission')
    rule_type = models.CharField(max_length=20, default='supplier_default')
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    fixed_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f'Commission for {self.supplier.company_name} — ₹{self.amount}'
