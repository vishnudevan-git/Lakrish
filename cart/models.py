from django.db import models
from django.conf import settings
from products.models import ProductVariant


class Cart(models.Model):
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart_items'
    )
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = ('customer', 'variant')

    def subtotal(self, distributor=None):
        """Use distributor price if available, else base variant price."""
        if distributor:
            dvp = self.variant.dist_prices.filter(distributor=distributor, is_active=True).first()
            if dvp:
                return dvp.selling_price * self.quantity
        return self.variant.selling_price * self.quantity

    def unit_price(self, distributor=None):
        if distributor:
            dvp = self.variant.dist_prices.filter(distributor=distributor, is_active=True).first()
            if dvp:
                return dvp.selling_price
        return self.variant.selling_price

    @property
    def product(self):
        return self.variant.product
