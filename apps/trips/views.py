import json
from uuid import UUID

from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache

from apps.accounts.services import AccountError, record_activity, require_user
from apps.accounts.views import api_operation, read_body

from . import services


@never_cache
def pending_membership(request: HttpRequest, **kwargs) -> JsonResponse:
    return JsonResponse(
        {"error": {"code": "NOT_IMPLEMENTED", "message": "Приглашения пока недоступны"}},
        status=501,
    )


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


@api_operation("GET", "PATCH", handle_unexpected=True)
def trip_detail(request: HttpRequest, trip_id: str) -> JsonResponse:
    user_id = require_user(request)
    try:
        identifier = UUID(trip_id)
    except ValueError:
        raise AccountError("RESOURCE_NOT_FOUND", "Поездка не найдена", 404) from None
    if request.method == "PATCH":
        result = services.update_trip(identifier, user_id, _read_trip_fields(request))
    else:
        result = services.read_trip(identifier, user_id)
    response = JsonResponse(result)
    record_activity(request)
    return response
