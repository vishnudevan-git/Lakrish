from django.db import models
from suppliers.models import Supplier


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    # 2-digit code used in SKU generation e.g. OR, DF, NU, SP, OT
    code = models.CharField(max_length=2, unique=True, blank=True,
                            help_text='2-char code for SKU (e.g. OR, DF, NU, SP)')
    image = models.ImageField(upload_to='categories/', blank=True)

    class Meta:
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self.slug[:2].upper()
        super().save(*args, **kwargs)


class Product(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    )
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name='products')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='products')
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='products/', blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=0.0)
    review_count = models.PositiveIntegerField(default=0)
    # SKU: {SUPPLIER_CODE(2)}{CATEGORY_CODE(2)}{SEQUENCE(4)} e.g. GF-OR-0001
    sku = models.CharField(max_length=20, unique=True, blank=True, db_index=True)
    # Soft delete — supplier deletes hide from supplier/distributor but stay in admin
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Master stock in base unit (grams/ml). All variants auto-calculate from this.
    master_stock_grams = models.PositiveIntegerField(
        verbose_name='Total Stock (base units)',
        default=0,
        help_text='Enter total stock in base units. e.g. 100kg = 100000, 500ml = 500. Leave 0 to manage each variant manually.'
    )
    # Master price per base unit (per gram/ml/unit)
    master_price_per_unit = models.DecimalField(
        max_digits=10, decimal_places=4, default=0,
        verbose_name='Price per base unit (₹)',
        help_text='Price per gram/ml/unit. e.g. if 1kg costs ₹200, enter 0.2 (₹ per gram)'
    )
    UNIT_CHOICES = (
        ('g', 'Grams (g)'),
        ('ml', 'Millilitres (ml)'),
        ('qty', 'Quantity (pieces)'),
    )
    master_unit = models.CharField(
        max_length=5, choices=UNIT_CHOICES, default='g',
        verbose_name='Stock unit'
    )
    PRICING_MODE_CHOICES = (
        ('auto', 'Auto'),
        ('manual', 'Manual'),
    )
    pricing_mode = models.CharField(
        max_length=6, choices=PRICING_MODE_CHOICES, default='auto',
        verbose_name='Pricing mode'
    )
    show_mrp = models.BooleanField(
        default=False,
        verbose_name='Show MRP',
        help_text='If enabled, MRP strikethrough is shown to customers and distributors cannot exceed MRP'
    )
    allow_loose_distribution = models.BooleanField(
        default=False,
        verbose_name='Allow Loose Distribution',
        help_text='If enabled, distributors can buy and sell this product in loose/bulk (by weight) without fixed packing'
    )
    charges_confirmed = models.BooleanField(
        default=False,
        verbose_name='Stockist Charges Confirmed',
        help_text='Set by stockist after adding handling charges. Product becomes visible to distributors only after this.'
    )

    def __str__(self):
        return f'[{self.sku}] {self.name}' if self.sku else self.name

    def save(self, *args, **kwargs):
        if not self.sku:
            self.sku = self._generate_sku()
        super().save(*args, **kwargs)

    def _generate_sku(self):
        """Format: {SUPPLIER_CODE(2)}{CATEGORY_CODE(2)}{SEQUENCE(4)}
        e.g. supplier_code=GF, category_code=OR → GF-OR-0001
        """
        sup_code = (self.supplier.code or 'XX').upper()[:2]
        cat_code = (self.category.code if self.category else 'XX').upper()[:2]
        prefix = f'{sup_code}{cat_code}'
        # Find highest sequence for this prefix
        last = (Product.objects.filter(sku__startswith=prefix)
                .order_by('-sku').values_list('sku', flat=True).first())
        if last:
            try:
                seq = int(last[-4:]) + 1
            except ValueError:
                seq = 1
        else:
            seq = 1
        return f'{prefix}{seq:04d}'

    def soft_delete(self):
        from django.utils import timezone
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.status = 'rejected'   # hide from storefront
        self.save()

    def restore(self):
        self.is_deleted = False
        self.deleted_at = None
        self.status = 'approved'
        self.save()

    def default_variant(self):
        return self.variants.filter(is_active=True).order_by('selling_price').first()

    def is_in_stock(self):
        return self.variants.filter(is_active=True, stock__gt=0).exists()

    def sync_variant_stocks(self):
        """Recalculate stock and price for all variants that have unit_grams set."""
        if self.master_stock_grams == 0:
            return
        for v in self.variants.filter(is_active=True, unit_grams__gt=0):
            v.stock = self.master_stock_grams // v.unit_grams
            # Auto-calculate price if master price is set
            if self.master_price_per_unit:
                from decimal import Decimal
                v.selling_price = round(Decimal(v.unit_grams) * self.master_price_per_unit, 2)
                # Only set MRP = selling_price if MRP is not already set higher
                # (supplier may have set a custom MRP via show_mrp)
                if not v.mrp or v.mrp <= v.selling_price:
                    v.mrp = v.selling_price
            ProductVariant.objects.filter(pk=v.pk).update(
                stock=v.stock,
                selling_price=v.selling_price,
                mrp=v.mrp,
            )


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    label = models.CharField(max_length=50)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    unit_grams = models.PositiveIntegerField(
        verbose_name='Unit size (g/ml)',
        default=0,
        help_text='Size of this variant in base units. e.g. 1kg=1000, 500g=500, 250g=250. Set 0 for manual stock.'
    )

    class Meta:
        ordering = ['selling_price']

    def __str__(self):
        return f'{self.product.name} — {self.label}'

    def discount_percent(self):
        if self.mrp and self.mrp > self.selling_price:
            return int(((self.mrp - self.selling_price) / self.mrp) * 100)
        return 0

    def is_in_stock(self):
        return self.stock > 0

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        price_changed = False
        if not is_new:
            try:
                old = ProductVariant.objects.get(pk=self.pk)
                price_changed = (old.selling_price != self.selling_price or old.mrp != self.mrp)
            except ProductVariant.DoesNotExist:
                pass
        super().save(*args, **kwargs)
        if is_new:
            VariantPriceHistory.objects.create(
                variant=self, mrp=self.mrp, selling_price=self.selling_price,
                changed_by='supplier', note='Initial price set',
            )
        elif price_changed:
            VariantPriceHistory.objects.create(
                variant=self, mrp=self.mrp, selling_price=self.selling_price,
                changed_by='supplier', note='Price updated by supplier',
            )
            # Flag all distributor prices for this variant as stale
            try:
                from distributors.models import DistributorVariantPrice
                DistributorVariantPrice.objects.filter(variant=self).update(
                    price_stale=True,
                    new_supplier_price=self.selling_price,
                )
            except Exception:
                pass


class VariantPriceHistory(models.Model):
    CHANGED_BY_CHOICES = (
        ('supplier', 'Supplier'),
        ('admin', 'Admin'),
        ('system', 'System'),
    )
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, related_name='price_history')
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    changed_by = models.CharField(max_length=10, choices=CHANGED_BY_CHOICES, default='supplier')
    note = models.CharField(max_length=200, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        return f'{self.variant} @ Rs.{self.selling_price} on {self.changed_at:%d %b %Y}'

    def discount_percent(self):
        if self.mrp and self.mrp > self.selling_price:
            return int(((self.mrp - self.selling_price) / self.mrp) * 100)
        return 0


class Wishlist(models.Model):
    user = models.ForeignKey(
        'accounts.User', on_delete=models.CASCADE, related_name='wishlist'
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='wishlisted_by')
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'product')

    def __str__(self):
        return f'{self.user.username} → {self.product.name}'


class ProductReview(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(
        'accounts.User', on_delete=models.CASCADE, related_name='reviews'
    )
    rating = models.PositiveSmallIntegerField(default=5)  # 1-5
    comment = models.TextField(blank=True)
    is_verified_purchase = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('product', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} rated {self.product.name} {self.rating}★'

    def save(self, *args, **kwargs):
        # Auto-detect if this is a verified purchase when creating the review
        if self.pk is None and not self.is_verified_purchase:
            from orders.models import OrderItem
            has_purchased = OrderItem.objects.filter(
                order__customer=self.user,
                order__status='delivered', # Only count if actually delivered
                product=self.product
            ).exists()
            self.is_verified_purchase = has_purchased
            
        super().save(*args, **kwargs)
