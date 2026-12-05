from django.urls import path

from . import views

urlpatterns = [
    path("", views.entry),
    path("api/v1/account/register", views.pending, name="account_register"),
    path("api/v1/account/login", views.pending, name="account_login"),
    path("api/v1/account/logout", views.pending, name="account_logout"),
    path("api/v1/trips", views.pending, name="trip_list_api"),
]
