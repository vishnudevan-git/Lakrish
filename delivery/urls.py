from django.urls import path
from . import api_views

app_name = 'delivery'

urlpatterns = [
    # Mobile App API Endpoints
    path('api/login/', api_views.CustomAuthToken.as_view(), name='api_login'),
    path('api/orders/', api_views.DeliveryOrderListAPI.as_view(), name='api_order_list'),
    path('api/orders/<int:pk>/update/', api_views.DeliveryOrderUpdateAPI.as_view(), name='api_order_update'),
]
