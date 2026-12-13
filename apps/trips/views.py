import json
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.urls import reverse

from apps.accounts.services import AccountError, record_activity, require_user
from apps.accounts.views import api_operation, read_body
from apps.voting.services import remove_user_votes

from . import services


def _read_trip_fields(request: HttpRequest) -> dict:
    try:
        fields = json.loads(read_body(request))
        if isinstance(fields, dict):
            return fields
    except (ValueError, RecursionError):
        pass
    raise AccountError("INVALID_INPUT", "Проверьте поля", 400)


@api_operation("GET", "POST", handle_unexpected=True)
def trip_collection(request: HttpRequest) -> JsonResponse:
    user_id = require_user(request)
    if request.method == "POST":
        trip = services.create_trip(user_id, _read_trip_fields(request))
        response = JsonResponse(trip, status=201)
    else:
        response = JsonResponse({"trips": services.list_trips(user_id)})
    record_activity(request)
    return response


@api_operation("GET", "PATCH", "DELETE", handle_unexpected=True)
def trip_detail(request: HttpRequest, trip_id: str) -> HttpResponse:
    user_id = require_user(request)
    try:
        identifier = UUID(trip_id)
    except ValueError:
        raise AccountError("RESOURCE_NOT_FOUND", "Поездка не найдена", 404) from None
    if request.method == "DELETE":
        _require_empty_body(request)
        services.delete_trip(identifier, user_id)
        record_activity(request)
        return HttpResponse(status=204)
    if request.method == "PATCH":
        result = services.update_trip(identifier, user_id, _read_trip_fields(request))
    else:
        result = services.read_trip(identifier, user_id)
    response = JsonResponse(result)
    record_activity(request)
    return response


def _require_empty_body(request: HttpRequest) -> None:
    if read_body(request):
        raise AccountError("INVALID_INPUT", "Проверьте поля", 400)


@api_operation("GET", handle_unexpected=True)
def trip_invitation(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    token = services.owner_invite_token(trip_id, require_user(request))
    url = request.build_absolute_uri(reverse("invitation", kwargs={"token": token}))
    record_activity(request)
    return JsonResponse({"invite_url": url})


@api_operation("GET", handle_unexpected=True)
def invitation_preview(request: HttpRequest, token: str) -> JsonResponse:
    title, _ = services.read_invitation(token)
    return JsonResponse({"title": title})


@api_operation("POST", handle_unexpected=True)
def invitation_join(request: HttpRequest, token: str) -> JsonResponse:
    user_id = require_user(request)
    _require_empty_body(request)
    result = services.join_invitation(token, user_id)
    record_activity(request)
    return JsonResponse(result)


@api_operation("GET", handle_unexpected=True)
def trip_members(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    members = services.read_members(trip_id, require_user(request))
    record_activity(request)
    return JsonResponse({"members": members})


@api_operation("POST", handle_unexpected=True)
def trip_leave(request: HttpRequest, trip_id: UUID) -> HttpResponse:
    user_id = require_user(request)
    _require_empty_body(request)
    services.leave_trip(trip_id, user_id, remove_user_votes)
    record_activity(request)
    return HttpResponse(status=204)


@api_operation("POST", handle_unexpected=True)
def trip_exclude(request: HttpRequest, trip_id: UUID, user_id: UUID) -> JsonResponse:
    owner_id = require_user(request)
    _require_empty_body(request)
    result = services.exclude_member(trip_id, owner_id, user_id, remove_user_votes)
    record_activity(request)
    return JsonResponse(result)
