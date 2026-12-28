from dataclasses import asdict
from uuid import UUID

from apps.accounts.services import AccountError
from apps.places.models import Place
from apps.trips.models import Membership, Status, Trip

from .cost import Cost, PlaceForCost, calculate_cost
from .models import FixedPlace


def fixed_ids(trip_id: UUID) -> set[UUID]:
    return set(FixedPlace.objects.filter(trip_id=trip_id).values_list("place_id", flat=True))


def calculate(trip_id: UUID) -> Cost:
    trip = Trip.objects.get(pk=trip_id)
    places = tuple(PlaceForCost(*row) for row in Place.objects.filter(trip_id=trip_id)
                   .values_list("id", "title", "price"))
    active = Membership.objects.filter(trip_id=trip_id, status=Status.ACTIVE).count()
    return calculate_cost(
        currency=trip.currency, places=places, fixed_ids=frozenset(fixed_ids(trip_id)), active_count=active,
    )


def cost_response(trip_id: UUID) -> dict:
    return asdict(calculate(trip_id))


def parse_place_ids(values: object) -> set[UUID]:
    if not isinstance(values, list):
        raise AccountError("INVALID_PLACE_IDS", "Список мест изменился. Обновите страницу", 400)
    if not values:
        raise AccountError("NO_PLACES_SELECTED", "Отметьте хотя бы одно место", 400)
    try:
        requested = {UUID(value) for value in values if isinstance(value, str)}
    except ValueError:
        requested = set()
    if len(requested) != len(values):
        raise AccountError("INVALID_PLACE_IDS", "Список мест изменился. Обновите страницу", 400)
    return requested


def require_place_ids(trip_id: UUID, place_ids: set[UUID]) -> None:
    count = Place.objects.filter(trip_id=trip_id, pk__in=place_ids).count()
    if count != len(place_ids):
        raise AccountError("INVALID_PLACE_IDS", "Список мест изменился. Обновите страницу", 400)


def fixation_state(trip_id: UUID, vote_totals: dict) -> dict:
    cost = cost_response(trip_id)
    selected = fixed_ids(trip_id)
    places = [
        {"id": pk, "title": title, "price": price, "vote_totals": vote_totals.get(pk)}
        for pk, title, price in Place.objects.filter(trip_id=trip_id).values_list("id", "title", "price")
    ]
    return {
        "is_fixed": bool(selected),
        "fixed_ids": [place["id"] for place in places if place["id"] in selected],
        "suggested_ids": [
            place["id"] for place in places
            if (totals := place["vote_totals"]) and totals["for_count"] > totals["against_count"]
        ],
        "places": places,
        "cost": cost,
    }


def fix_places(trip_id: UUID, values: object) -> None:
    requested = parse_place_ids(values)
    selected = fixed_ids(trip_id)
    if selected:
        if selected != requested:
            raise AccountError("ALREADY_FIXED", "Сначала снимите фиксацию", 409)
        return
    require_place_ids(trip_id, requested)
    FixedPlace.objects.bulk_create([FixedPlace(trip_id=trip_id, place_id=pk) for pk in requested])


def clear_fixation(trip_id: UUID) -> None:
    FixedPlace.objects.filter(trip_id=trip_id).delete()
