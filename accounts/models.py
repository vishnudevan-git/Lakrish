from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('supplier', 'Supplier'),
        ('stockist', 'Stockist'),
        ('distributor', 'Distributor'),
        ('customer', 'Customer'),
    )
    role = models.CharField(max_length=15, choices=ROLE_CHOICES, default='customer')
    roles = models.CharField(max_length=100, blank=True, default='',
                             help_text='All roles this user has, comma-separated')
    phone = models.CharField(max_length=15, blank=True)
    pincode = models.CharField(max_length=6, blank=True, help_text='Default delivery pincode')
    distributor = models.ForeignKey(
        'distributors.Distributor', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='customers'
    )
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.CharField(max_length=50, blank=True)
    preferred_language = models.CharField(max_length=10, blank=True, default='')
    dark_mode = models.BooleanField(default=False)
    telegram_id = models.BigIntegerField(null=True, blank=True, unique=True,
                                         help_text='Telegram user ID for bot access')

    def get_roles_list(self):
        if self.roles:
            return [r.strip() for r in self.roles.split(',') if r.strip()]
        return [self.role]

    def has_multiple_roles(self):
        return len(self.get_roles_list()) > 1

    def add_role(self, role):
        current = self.get_roles_list()
        if role not in current:
            current.append(role)
        self.roles = ','.join(current)
        if not self.role or self.role == 'customer':
            self.role = current[0]

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError
        from accounts.utils import is_valid_username
        if self.username and not is_valid_username(self.username):
            raise ValidationError({'username': 'Username must be a valid mobile number or email ID.'})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        roles = self.get_roles_list()

        # If user is a distributor, always tag their customer account to their own profile
        if 'distributor' in roles:
            try:
                prof = self.distributor_profile
                if prof and self.distributor != prof:
                    self.distributor = prof
                    super().save(update_fields=['distributor'])
            except Exception:
                pass
        # If user has customer role and distributor role, ensure they're tagged to own profile
        elif 'customer' in roles and self.distributor:
            # Check if this customer's distributor user also has this user as their profile
            # (prevents circular issues)
            pass

    def is_admin(self):
        return self.role == 'admin' or self.is_superuser

    def is_supplier(self):
        return self.role == 'supplier'

    def is_distributor(self):
        return self.role == 'distributor'

    def is_customer(self):
        return self.role == 'customer'

    def soft_delete(self, deleted_by=''):
        from django.utils import timezone
        self.is_deleted = True
        self.is_active = False
        self.deleted_at = timezone.now()
        self.deleted_by = deleted_by
        self.save()

    def restore(self):
        self.is_deleted = False
        self.is_active = True
        self.deleted_at = None
        self.deleted_by = ''
        self.save()


class PasswordResetRequest(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('resolved', 'Resolved'),
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reset_requests')
    requested_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='resolved_resets'
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['-requested_at']

    def __str__(self):
        return f'Reset request for {self.user} — {self.status}'


class CustomerAddress(models.Model):
    LABEL_CHOICES = (
        ('Home', 'Home'),
        ('Work', 'Work'),
        ('Other', 'Other'),
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='delivery_addresses')
    label = models.CharField(max_length=20, choices=LABEL_CHOICES, default='Home')
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    door_number = models.CharField(max_length=50)
    street_details = models.CharField(max_length=200)
    locality = models.CharField(max_length=100)
    post_office = models.CharField(max_length=100, blank=True, help_text='Village / Post Office name')
    taluk = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100)
    district = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=10)
    google_map_link = models.URLField(blank=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ['-is_default', '-pk']

    def __str__(self):
        return f"{self.label} - {self.name}"

    def get_full_address(self):
        parts = [self.door_number, self.street_details, self.locality, self.city, self.pincode]
        return ", ".join(p for p in parts if p)

    def save(self, *args, **kwargs):
        if self.is_default:
            CustomerAddress.objects.filter(user=self.user).update(is_default=False)
        super().save(*args, **kwargs)

