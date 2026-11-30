from django.urls import path

from . import views

urlpatterns = [
    path('health/', views.health),
    path('api/auth/login/', views.login),
    path('api/auth/logout/', views.logout),
    path('api/auth/me/', views.me),
]