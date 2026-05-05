from django.urls import path
from . import views

app_name = 'distributors'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('products/', views.product_catalogue, name='product_catalogue'),
    path('products/export/', views.catalogue_export, name='catalogue_export'),
    path('products/import/', views.catalogue_import, name='catalogue_import'),
    path('products/apply-global-pricing/', views.apply_global_pricing, name='apply_global_pricing'),
    path('products/<int:product_pk>/save/', views.save_product_listing, name='save_product_listing'),
    path('orders/', views.order_list, name='order_list'),
    path('orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('customers/', views.customer_list, name='customer_list'),
    path('earnings/', views.earnings, name='earnings'),
    path('settings/', views.settings_view, name='settings'),
    path('price-history/', views.price_history, name='price_history'),
    path('reset-requests/', views.reset_requests, name='reset_requests'),
    path('delivery-slots/', views.delivery_slots, name='delivery_slots'),
    path('earnings-summary/', views.earnings_summary, name='earnings_summary'),
    path('claim-customer/', views.claim_customer, name='claim_customer'),
    path('my-stock/', views.my_stock, name='my_stock'),
    path('restock-requests/', views.restock_requests, name='restock_requests'),
    path('rewards/', views.reward_settings, name='reward_settings'),
    path('rewards/adjust/', views.reward_adjust, name='reward_adjust'),
    path('orders/<int:order_pk>/allocate-reward/', views.allocate_reward, name='allocate_reward'),
    path('orders/<int:order_pk>/fulfill-backorder/', views.fulfill_backorder, name='fulfill_backorder'),
    path('customers/<int:customer_pk>/reset-password/', views.reset_customer_password, name='reset_customer_password'),
    path('customers/<int:customer_pk>/delete/', views.delete_customer, name='delete_customer'),
    path('customers/<int:customer_pk>/', views.customer_detail, name='customer_detail'),
    path('storefront/', views.storefront, name='storefront'),
    path('delivery-zones/', views.delivery_zones, name='delivery_zones'),
]
