from contextlib import contextmanager
from datetime import date
from typing import Literal
from uuid import UUID

from django.db import connection, transaction
from django.db.models import Exists, OuterRef

from apps.accounts.services import AccountError
from apps.places.services import validate_title
from apps.planning.models import FixedPlace
from apps.planning.services import cost_response, fixed_ids

from .invite_tokens import valid_invite_token
from .models import Currency, Membership, Role, Status, Trip


def _denied() -> AccountError:
    return AccountError("TRIP_ACCESS_DENIED", "У вас нет доступа к поездке", 403)


def _owner_required() -> AccountError:
    return AccountError("OWNER_REQUIRED", "Это может сделать только владелец поездки", 403)


def _invitation_not_found() -> AccountError:
    return AccountError("INVITATION_NOT_FOUND", "Поездка не найдена", 404)


def _owner_cannot_leave() -> AccountError:
    return AccountError("OWNER_CANNOT_LEAVE", "Владелец не может покинуть поездку", 409)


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


def _describe(trip: Trip, role: str, is_fixed: bool = False) -> dict:
    return {
        "id": str(trip.id),
        "title": trip.title,
        "start_date": trip.start_date,
        "end_date": trip.end_date,
        "destination": trip.destination,
        "currency": trip.currency,
        "created_at": trip.created_at.isoformat(),
        "role": role,
        "is_fixed": is_fixed,
    }


def list_trips(user_id: UUID) -> list[dict]:
    memberships = (
        Membership.objects.filter(user_id=user_id, status=Status.ACTIVE)
        .select_related("trip")
        .annotate(is_fixed=Exists(FixedPlace.objects.filter(trip_id=OuterRef("trip_id"))))
        .order_by("-trip__created_at", "-trip_id")
    )
    return [_describe(member.trip, member.role, member.is_fixed) for member in memberships]


def read_trip(trip_id: UUID, user_id: UUID) -> dict:
    member = _require_membership(trip_id, user_id)
    return _describe(member.trip, member.role, member.is_fixed)


def _active_memberships(trip_id: UUID):
    return Membership.objects.filter(trip_id=trip_id, status=Status.ACTIVE)


def active_count(trip_id: UUID) -> int:
    return _active_memberships(trip_id).count()


def _require_membership(trip_id: UUID, user_id: UUID, *, lock: bool = False) -> Membership:
    members = (
        _active_memberships(trip_id).filter(user_id=user_id).select_related("trip")
        .annotate(is_fixed=Exists(FixedPlace.objects.filter(trip_id=OuterRef("trip_id"))))
    )
    if lock:
        # Serialize writes and cancellations by this member, not by the whole trip.
        members = members.select_for_update(of=("self",), no_key=True)
    member = members.first()
    if member is None:
        raise _denied()
    return member


def _require_owner(trip_id: UUID, user_id: UUID) -> Membership:
    member = _require_membership(trip_id, user_id)
    if member.role != Role.OWNER:
        raise _owner_required()
    return member


def _locked_trip(trip_id: UUID) -> Trip:
    trip = Trip.objects.select_for_update().filter(pk=trip_id).first()
    if trip is None:
        raise _denied()
    return trip


@contextmanager
def trip_access(
    trip_id: UUID, user_id: UUID, *, owner: bool = False,
    lock_mode: Literal["exclusive", "key_share", "vote"] = "exclusive",
):
    """Lock the trip before authorization, and keep it locked until the operation ends."""
    with transaction.atomic():
        if lock_mode in ("key_share", "vote"):
            # The place listing does not depend on vote rows. It may run with
            # a vote, but membership changes and deletion still exclude it.
            table = connection.ops.quote_name(Trip._meta.db_table)
            column = connection.ops.quote_name(Trip._meta.pk.column)
            with connection.cursor() as cursor:
                cursor.execute(f"SELECT 1 FROM {table} WHERE {column} = %s FOR KEY SHARE", [trip_id])
                if cursor.fetchone() is None:
                    raise _denied()
        else:
            _locked_trip(trip_id)
        member = (_require_owner(trip_id, user_id) if owner else
                  _require_membership(trip_id, user_id, lock=lock_mode == "vote"))
        yield member.trip, member.role


@transaction.atomic
def create_trip(user_id: UUID, values: dict) -> dict:
    trip = Trip.objects.create(**_validate(values))
    Membership.objects.create(trip=trip, user_id=user_id, role=Role.OWNER)
    return _describe(trip, Role.OWNER)


@transaction.atomic
def update_trip(trip_id: UUID, user_id: UUID, values: dict) -> dict:
    trip = _locked_trip(trip_id)
    _require_owner(trip_id, user_id)

    changes = _validate(values, trip)
    for field, value in changes.items():
        setattr(trip, field, value)
    if changes:
        trip.save(update_fields=changes.keys())

    cost = cost_response(trip_id)
    return {"trip": _describe(trip, Role.OWNER, cost["basis"] == "fixed"), "cost": cost}


def delete_trip(trip_id: UUID, user_id: UUID) -> None:
    with trip_access(trip_id, user_id, owner=True) as (trip, _):
        trip.delete()


def owner_invite_token(trip_id: UUID, user_id: UUID) -> str:
    return _require_owner(trip_id, user_id).trip.invite_token


def _invitation_trips(token: str):
    if not valid_invite_token(token):
        raise _invitation_not_found()
    return Trip.objects.filter(invite_token=token)


def read_invitation(token: str, user_id: UUID | None = None) -> tuple[str, UUID | None]:
    trips = _invitation_trips(token)
    if user_id is not None:
        trips = trips.annotate(viewer_is_member=Exists(Membership.objects.filter(
            trip_id=OuterRef("id"), user_id=user_id, status=Status.ACTIVE,
        )))
        result = trips.values_list("id", "title", "viewer_is_member").first()
        if result is None:
            raise _invitation_not_found()
        trip_id, title, is_member = result
        return title, trip_id if is_member else None

    title = trips.values_list("title", flat=True).first()
    if title is None:
        raise _invitation_not_found()
    return title, None


@transaction.atomic
def join_invitation(token: str, user_id: UUID) -> dict:
    trip_id = (
        _invitation_trips(token).select_for_update()
        .values_list("id", flat=True).first()
    )
    if trip_id is None:
        raise _invitation_not_found()
    membership = Membership.objects.filter(trip_id=trip_id, user_id=user_id).first()
    if membership and membership.status == Status.EXCLUDED:
        raise AccountError("MEMBER_EXCLUDED", "Вы исключены из поездки", 403)
    if membership and membership.status == Status.ACTIVE:
        return {"trip_id": trip_id, "role": membership.role, "already_member": True}
    if active_count(trip_id) >= 30:
        raise AccountError("TRIP_FULL", "Поездка заполнена", 409)
    if membership is None:
        Membership.objects.create(trip_id=trip_id, user_id=user_id, role=Role.COMPANION)
    else:
        membership.status = Status.ACTIVE
        membership.save(update_fields=["status"])
    return {"trip_id": trip_id, "role": Role.COMPANION, "already_member": False}


def _describe_members(memberships) -> list[dict]:
    rows = sorted(
        memberships.values_list("user_id", "user__name", "role"),
        key=lambda item: (item[2] != Role.OWNER, item[1].casefold(), item[0]),
    )
    return [{"user_id": user_id, "name": name, "role": role} for user_id, name, role in rows]


def read_members(trip_id: UUID, user_id: UUID) -> list[dict]:
    active = _active_memberships(trip_id)
    result = _describe_members(active.filter(Exists(active.filter(user_id=user_id))))
    if not result:
        raise _denied()
    return result


@transaction.atomic
def leave_trip(trip_id: UUID, user_id: UUID, remove_votes) -> None:
    _locked_trip(trip_id)
    member = _require_membership(trip_id, user_id)
    if member.role == Role.OWNER:
        raise _owner_cannot_leave()
    member.status = Status.LEFT
    member.save(update_fields=["status"])
    if not fixed_ids(trip_id):
        remove_votes(trip_id, user_id)


@transaction.atomic
def exclude_member(trip_id: UUID, owner_id: UUID, target_id: UUID, remove_votes) -> dict:
    _locked_trip(trip_id)
    _require_owner(trip_id, owner_id)
    member = Membership.objects.filter(trip_id=trip_id, user_id=target_id).first()
    if member is None or member.status == Status.LEFT:
        raise AccountError("RESOURCE_NOT_FOUND", "Участник не найден", 404)
    if member.role == Role.OWNER:
        raise _owner_cannot_leave()
    if member.status != Status.EXCLUDED:
        member.status = Status.EXCLUDED
        member.save(update_fields=["status"])
        if not fixed_ids(trip_id):
            remove_votes(trip_id, target_id)
    return {"members": _describe_members(_active_memberships(trip_id)), "cost": cost_response(trip_id)}
