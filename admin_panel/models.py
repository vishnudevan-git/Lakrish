from django.db import models


class SiteSettings(models.Model):
    """Singleton model for site-wide branding. Only one row should exist."""
    site_name = models.CharField(max_length=100, default='LaKrish Mart')
    tagline = models.CharField(max_length=200, blank=True, default='Fresh Organic Goodness Delivered to Your Door')
    logo = models.ImageField(upload_to='site/', blank=True, null=True)
    footer_text = models.CharField(max_length=300, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Site Settings'

    def __str__(self):
        return self.site_name

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
