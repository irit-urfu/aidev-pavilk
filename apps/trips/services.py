from dataclasses import asdict
from datetime import date
from uuid import UUID

from django.db import transaction

from apps.accounts.services import AccountError
from apps.places.services import validate_title
from apps.planning.cost import calculate_cost

from .models import Currency, Membership, Role, Status, Trip


def _denied() -> AccountError:
    return AccountError("TRIP_ACCESS_DENIED", "У вас нет доступа к поездке", 403)


def _parse_text(value: object) -> str:
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("Некорректное значение")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Некорректное значение") from None
    return value


def _optional_date(value: object) -> date | None:
    if value is None:
        return None
    try:
        text = _parse_text(value)
        parsed = date.fromisoformat(text)
        if parsed.isoformat() == text:
            return parsed
    except ValueError:
        pass
    raise ValueError("Некорректная дата")


def _currency(value: object) -> str:
    value = _parse_text(value)
    if value not in Currency.values:
        raise ValueError("Выберите валюту")
    return value


def _optional_destination(value: object) -> str | None:
    return None if value is None else _parse_text(value).strip() or None


def _title(value: object) -> str:
    return validate_title("" if value is None else _parse_text(value))


EDITABLE_FIELDS = {
    "title": _title,
    "start_date": _optional_date,
    "end_date": _optional_date,
    "destination": _optional_destination,
    "currency": _currency,
}


def _validate(values: dict, current: Trip | None = None) -> dict:
    parsed = {}
    errors = {}
    for field, validator in EDITABLE_FIELDS.items():
        if field in values or (field == "title" and current is None):
            try:
                parsed[field] = validator(values.get(field))
            except ValueError as error:
                errors[field] = str(error)

    start = parsed.get("start_date", current.start_date if current else None)
    end = parsed.get("end_date", current.end_date if current else None)
    if not errors.keys() & {"start_date", "end_date"} and start and end and start > end:
        errors["end_date"] = "Дата окончания раньше даты начала"
    if errors:
        raise AccountError("INVALID_INPUT", "Проверьте поля", 400, errors)
    return parsed


def _describe(trip: Trip, role: str) -> dict:
    return {
        "id": str(trip.id),
        "title": trip.title,
        "start_date": trip.start_date,
        "end_date": trip.end_date,
        "destination": trip.destination,
        "currency": trip.currency,
        "created_at": trip.created_at.isoformat(),
        "role": role,
        "is_fixed": False,
    }


def list_trips(user_id: UUID) -> list[dict]:
    memberships = (
        Membership.objects.filter(user_id=user_id, status=Status.ACTIVE)
        .select_related("trip")
        .order_by("-trip__created_at", "-trip_id")
    )
    return [_describe(member.trip, member.role) for member in memberships]


def read_trip(trip_id: UUID, user_id: UUID) -> dict:
    member = (
        Membership.objects.filter(trip_id=trip_id, user_id=user_id, status=Status.ACTIVE)
        .select_related("trip")
        .first()
    )
    if member is None:
        raise _denied()
    return _describe(member.trip, member.role)


@transaction.atomic
def create_trip(user_id: UUID, values: dict) -> dict:
    trip = Trip.objects.create(**_validate(values))
    Membership.objects.create(trip=trip, user_id=user_id, role=Role.OWNER)
    return _describe(trip, Role.OWNER)


@transaction.atomic
def update_trip(trip_id: UUID, user_id: UUID, values: dict) -> dict:
    trip = Trip.objects.select_for_update().filter(pk=trip_id).first()
    if trip is None:
        raise _denied()
    membership = Membership.objects.filter(
        trip_id=trip.id, user_id=user_id, status=Status.ACTIVE
    ).first()
    if membership is None:
        raise _denied()
    if membership.role != Role.OWNER:
        raise AccountError("OWNER_REQUIRED", "Это может сделать только владелец поездки", 403)

    changes = _validate(values, trip)
    for field, value in changes.items():
        setattr(trip, field, value)
    if changes:
        trip.save(update_fields=changes.keys())

    cost = calculate_cost(
        currency=trip.currency,
        places=(),
        fixed_ids=frozenset(),
        active_count=Membership.objects.filter(trip_id=trip_id, status=Status.ACTIVE).count(),
    )
    return {"trip": _describe(trip, Role.OWNER), "cost": asdict(cost)}
