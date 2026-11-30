from django.urls import path

from . import views

urlpatterns = [
    path('health/', views.health),
    path('api/auth/login/', views.login),
    path('api/auth/logout/', views.logout),
    path('api/auth/me/', views.me),
    path('api/map/', views.warehouse_map),
    path('api/pallets/load/', views.load_pallet),
    path('api/pallets/unload/', views.unload_pallet),
    path('api/shuttle/', views.shuttle_status),
    path('api/dashboard/', views.dashboard),
]