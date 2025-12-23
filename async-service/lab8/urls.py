# app/urls.py
from django.urls import path
from app import views 

urlpatterns = [
    path('api/async/calculate/', views.start_calculation, name='start_calculation'),
    path('api/async/status/', views.get_calculation_status, name='all_status'),
    path('api/async/status/<int:world_id>/', views.get_calculation_status, name='status'),
    path('api/async/long-poll/<int:world_id>/', views.long_poll_status, name='long_poll_status'),
    path('api/async/health/', views.health_check, name='health_check'),
]
