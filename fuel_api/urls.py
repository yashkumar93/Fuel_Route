from django.urls import path
from . import views

app_name = 'fuel_api'

urlpatterns = [
    path('', views.api_root, name='api_root'),
    path('health/', views.health, name='health'),
    path('route/optimize/', views.optimize_route, name='optimize_route'),
]
