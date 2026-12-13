from django.urls import path

from . import pages, views


urlpatterns = [
    path("trips", pages.trip_list, name="trip_list"),
    path("trips/new", pages.trip_form, name="trip_new"),
    path("trips/<uuid:trip_id>/edit", pages.trip_form, name="trip_edit"),
    path("api/v1/trips", views.trip_collection, name="trip_list_api"),
    path("api/v1/trips/<uuid:trip_id>", views.trip_detail, name="trip_detail_api"),
]
