from django.urls import path
from django.http import JsonResponse
from django.views.decorators.cache import never_cache

from . import pages, views


@never_cache
def pending_mvp(request, **kwargs):
    return JsonResponse({"error": {"code": "NOT_IMPLEMENTED", "message": "Действие недоступно"}}, status=501)


urlpatterns = [
    path("trips", pages.trip_list, name="trip_list"),
    path("trips/new", pages.trip_form, name="trip_new"),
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
    path("api/v1/trips/<uuid:trip_id>/places", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/places/<uuid:place_id>", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/cost", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/polls", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/polls/latest", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/polls/<uuid:poll_id>/results", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/polls/<uuid:poll_id>/close", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/polls/<uuid:poll_id>/places/<uuid:place_id>/my-vote", pending_mvp),
    path("api/v1/trips/<uuid:trip_id>/fixation", pending_mvp),
]
