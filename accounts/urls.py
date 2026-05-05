from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('login/password/', views.login_password, name='login_password'),
    path('logout/', views.logout_view, name='logout'),
    path('register/prompt/', views.register_prompt, name='register_prompt'),
    path('register/', views.register_customer, name='register'),
    path('profile/', views.profile, name='profile'),
    path('pick-role/', views.pick_role, name='pick_role'),
    path('switch-role/', views.switch_role, name='switch_role'),
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('preferences/', views.save_preferences, name='save_preferences'),
    path('toggle-dark/', views.toggle_dark_mode, name='toggle_dark'),
    path('addresses/', views.manage_addresses, name='addresses'),
    path('addresses/delete/<int:pk>/', views.delete_address, name='delete_address'),
    path('rewards/', views.my_rewards, name='my_rewards'),
]
