from django.urls import path

from . import pages, views, workspace_api


urlpatterns = [
    path("trips", pages.trip_list, name="trip_list"),
    path("trips/new", pages.trip_form, name="trip_new"),
    path("trips/<uuid:trip_id>", pages.workspace, name="trip_workspace"),
    path("trips/<uuid:trip_id>/edit", pages.trip_form, name="trip_edit"),
    path("trips/<uuid:trip_id>/members", pages.trip_members, name="trip_members"),
    path("invitations/<str:token>", pages.invitation, name="invitation"),
    path("api/v1/trips", views.trip_collection, name="trip_list_api"),
    path("api/v1/trips/<str:trip_id>", views.trip_detail, name="trip_detail_api"),
    path("api/v1/trips/<uuid:trip_id>/invitation", views.trip_invitation, name="trip_invitation_api"),
    path("api/v1/trips/<uuid:trip_id>/members", views.trip_members, name="trip_members_api"),
    path("api/v1/trips/<uuid:trip_id>/members/self/leave", views.trip_leave, name="trip_leave_api"),
    path(
        "api/v1/trips/<uuid:trip_id>/members/<uuid:user_id>/exclude",
        views.trip_exclude,
        name="trip_exclude_api",
    ),
    path("api/v1/invitations/<str:token>", views.invitation_preview, name="invitation_api"),
    path("api/v1/invitations/<str:token>/join", views.invitation_join, name="invitation_join_api"),
    path("api/v1/trips/<uuid:trip_id>/places", workspace_api.place_collection),
    path("api/v1/trips/<uuid:trip_id>/places/<uuid:place_id>", workspace_api.place_detail),
    path("api/v1/trips/<uuid:trip_id>/cost", workspace_api.cost),
    path("api/v1/trips/<uuid:trip_id>/polls", workspace_api.start_poll),
    path("api/v1/trips/<uuid:trip_id>/polls/latest", workspace_api.latest_poll),
    path("api/v1/trips/<uuid:trip_id>/polls/<uuid:poll_id>/results", workspace_api.poll_results),
    path("api/v1/trips/<uuid:trip_id>/polls/<uuid:poll_id>/close", workspace_api.close_poll),
    path("api/v1/trips/<uuid:trip_id>/polls/<uuid:poll_id>/places/<uuid:place_id>/my-vote", workspace_api.put_vote),
    path("api/v1/trips/<uuid:trip_id>/fixation", workspace_api.fixation),
]
