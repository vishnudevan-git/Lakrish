from django.db import models
from django.conf import settings


class Supplier(models.Model):
    STATUS_CHOICES = (
        ('approved', 'Approved'),
        ('suspended', 'Suspended'),
    )
    CATEGORY_CHOICES = (
        ('organic', 'Organic Products'),
        ('dry_fruits', 'Dry Fruits'),
        ('nuts', 'Nuts'),
        ('spices', 'Spices'),
        ('other', 'Other'),
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='supplier_profile'
    )
    company_name = models.CharField(max_length=200)
    # 2-char supplier code used in SKU e.g. GF = Green Farms
    code = models.CharField(max_length=2, blank=True,
                            help_text='2-char code for SKU (e.g. GF, NB, SV)')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='approved')
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=10.00)
    address = models.TextField(blank=True, help_text='Pickup address for stockist')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.company_name

    def save(self, *args, **kwargs):
        if not self.code:
            # Auto-generate from company name initials
            words = self.company_name.split()
            if len(words) >= 2:
                self.code = (words[0][0] + words[1][0]).upper()
            else:
                self.code = self.company_name[:2].upper()
        super().save(*args, **kwargs)
