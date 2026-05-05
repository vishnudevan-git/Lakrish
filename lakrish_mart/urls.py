from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.conf.urls.i18n import i18n_patterns
import django.views.i18n as i18n_views
from django.views.generic import TemplateView

urlpatterns = [
    path('i18n/', include('django.conf.urls.i18n')),
    path('django-admin/', admin.site.urls),
    path('robots.txt', TemplateView.as_view(template_name='robots.txt', content_type='text/plain')),
    path('', include('products.urls')),
    path('accounts/', include('accounts.urls')),
    path('supplier/', include('suppliers.urls')),
    path('cart/', include('cart.urls')),
    path('orders/', include('orders.urls')),
    path('payments/', include('payments.urls')),
    path('admin-panel/', include('admin_panel.urls')),
    path('delivery/', include('delivery.urls')),
    path('distributor/', include('distributors.urls')),
    path('support/', include('support.urls')),
    path('stockist/', include('stockist.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
