from django.urls import path
from . import views

app_name = 'stockist'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('inventory/', views.inventory, name='inventory'),
    path('processing-charges/', views.processing_charges, name='processing_charges'),
    path('processing-charges/overview/', views.charges_overview, name='charges_overview'),
    path('processing-charges/download/', views.charges_download, name='charges_download'),
    path('processing-charges/upload/', views.charges_upload, name='charges_upload'),
    path('restock-requests/', views.restock_requests, name='restock_requests'),
    path('orders/', views.order_list, name='order_list'),
    path('orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('distributor-restock/', views.distributor_restock, name='distributor_restock'),
]
