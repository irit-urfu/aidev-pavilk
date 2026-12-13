from django.urls import path

from . import pages, views


urlpatterns = [
    path("trips", pages.trip_list, name="trip_list"),
    path("trips/new", pages.trip_form, name="trip_new"),
    path("trips/<uuid:trip_id>/edit", pages.trip_form, name="trip_edit"),
    path("trips/<uuid:trip_id>/members", views.pending_membership, name="trip_members"),
    path("invitations/<str:token>", views.pending_membership, name="invitation"),
    path("api/v1/trips", views.trip_collection, name="trip_list_api"),
    path("api/v1/trips/<str:trip_id>", views.trip_detail, name="trip_detail_api"),
    path("api/v1/trips/<uuid:trip_id>/invitation", views.pending_membership, name="trip_invitation_api"),
    path("api/v1/trips/<uuid:trip_id>/members", views.pending_membership, name="trip_members_api"),
    path("api/v1/trips/<uuid:trip_id>/members/self/leave", views.pending_membership, name="trip_leave_api"),
    path(
        "api/v1/trips/<uuid:trip_id>/members/<uuid:user_id>/exclude",
        views.pending_membership,
        name="trip_exclude_api",
    ),
    path("api/v1/invitations/<str:token>", views.pending_membership, name="invitation_api"),
    path("api/v1/invitations/<str:token>/join", views.pending_membership, name="invitation_join_api"),
]
