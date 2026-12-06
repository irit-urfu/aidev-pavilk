from django.urls import path

from . import pages, views

urlpatterns = [
    path("", pages.entry, name="account_entry"),
    path("trips", pages.trips, name="trip_list"),
    path("api/v1/account/register", views.register, name="account_register"),
    path("api/v1/account/login", views.login, name="account_login"),
    path("api/v1/account/logout", views.logout, name="account_logout"),
    path("api/v1/trips", views.trips, name="trip_list_api"),
]
