from uuid import UUID

from django.http import HttpRequest, JsonResponse

from apps.accounts.services import record_activity, require_user
from apps.accounts.views import api_operation
from apps.places import services as places
from apps.planning import services as planning
from apps.voting import services as voting

from .services import trip_access
from .views import _read_trip_fields, _require_empty_body


def _reply(request: HttpRequest, result: dict, status: int = 200) -> JsonResponse:
    record_activity(request)
    return JsonResponse(result, status=status)


@api_operation("GET", "POST", handle_unexpected=True)
def place_collection(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    user_id = require_user(request)
    mode = "key_share" if request.method == "GET" else "exclusive"
    with trip_access(trip_id, user_id, lock_mode=mode) as (_, role):
        selected = planning.fixed_ids(trip_id)
        if request.method == "POST":
            place = places.add_place(trip_id, user_id, _read_trip_fields(request))
            result = {"place": places.describe_place(place, user_id, role, selected),
                      "cost": planning.cost_response(trip_id)}
            return _reply(request, result, 201)
        result = {"places": [
            places.describe_place(place, user_id, role, selected) for place in places.read_places(trip_id)
        ], "cost": planning.cost_response(trip_id)}
        return _reply(request, result)


@api_operation("GET", "PATCH", "DELETE", handle_unexpected=True)
def place_detail(request: HttpRequest, trip_id: UUID, place_id: UUID) -> JsonResponse:
    user_id = require_user(request)
    with trip_access(trip_id, user_id) as (_, role):
        place = places.read_place(trip_id, place_id)
        if request.method == "DELETE":
            _require_empty_body(request)
            places.delete_place(place, user_id, role)
            cost = planning.cost_response(trip_id)
            return _reply(request, {"is_fixed": cost["basis"] == "fixed", "cost": cost})
        selected = planning.fixed_ids(trip_id)
        if request.method == "PATCH":
            places.update_place(place, user_id, role, _read_trip_fields(request))
            result = {"place": places.describe_place(place, user_id, role, selected),
                      "cost": planning.cost_response(trip_id)}
        else:
            result = places.describe_place(place, user_id, role, selected)
        return _reply(request, result)


@api_operation("GET", handle_unexpected=True)
def cost(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    with trip_access(trip_id, require_user(request)):
        return _reply(request, planning.cost_response(trip_id))


@api_operation("GET", handle_unexpected=True)
def latest_poll(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    user = require_user(request)
    with trip_access(trip_id, user) as (_, role):
        return _reply(request, voting.latest_poll(trip_id, user, role))


@api_operation("POST", handle_unexpected=True)
def start_poll(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    user = require_user(request)
    with trip_access(trip_id, user, owner=True):
        return _reply(request, voting.start_poll(trip_id, user, _read_trip_fields(request).get("place_ids")), 201)


@api_operation("GET", handle_unexpected=True)
def poll_results(request: HttpRequest, trip_id: UUID, poll_id: UUID) -> JsonResponse:
    user = require_user(request)
    with trip_access(trip_id, user) as (_, role):
        return _reply(request, voting.poll_results(trip_id, poll_id, user, role))


@api_operation("POST", handle_unexpected=True)
def close_poll(request: HttpRequest, trip_id: UUID, poll_id: UUID) -> JsonResponse:
    user = require_user(request)
    with trip_access(trip_id, user, owner=True):
        _require_empty_body(request)
        return _reply(request, voting.close_poll(trip_id, poll_id, user))


@api_operation("PUT", handle_unexpected=True)
def put_vote(request: HttpRequest, trip_id: UUID, poll_id: UUID, place_id: UUID) -> JsonResponse:
    user = require_user(request)
    with trip_access(trip_id, user, lock_mode="no_key"):
        return _reply(request, voting.put_vote(trip_id, poll_id, place_id, user, _read_trip_fields(request)))


@api_operation("GET", "PUT", "DELETE", handle_unexpected=True)
def fixation(request: HttpRequest, trip_id: UUID) -> JsonResponse:
    with trip_access(trip_id, require_user(request), owner=True):
        if request.method == "PUT":
            planning.fix_places(trip_id, _read_trip_fields(request).get("place_ids"))
        if request.method == "DELETE":
            _require_empty_body(request)
            planning.clear_fixation(trip_id)
        return _reply(request, planning.fixation_state(trip_id, voting.latest_totals(trip_id)))
