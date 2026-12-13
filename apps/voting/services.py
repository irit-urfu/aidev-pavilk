from uuid import UUID

from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.services import AccountError
from apps.places.models import Place
from apps.planning.services import cost_response, fixed_ids, parse_place_ids, require_place_ids

from .models import Poll, PollPlace, Vote


def _totals(poll_id: UUID) -> dict:
    entries = PollPlace.objects.filter(poll_id=poll_id).values_list("place_id", flat=True)
    totals = {place_id: {"for_count": 0, "against_count": 0} for place_id in entries}
    rows = Vote.objects.filter(poll_id=poll_id).values("place_id").annotate(
        for_count=Count("user_id", filter=Q(choice="for")),
        against_count=Count("user_id", filter=Q(choice="against")),
    )
    for row in rows:
        totals[row["place_id"]] = {"for_count": row["for_count"], "against_count": row["against_count"]}
    return totals


def latest_totals(trip_id: UUID) -> dict:
    poll_id = Poll.objects.filter(trip_id=trip_id).values_list("id", flat=True).first()
    return _totals(poll_id) if poll_id else {}


def _poll(trip_id: UUID, poll_id: UUID) -> Poll:
    poll = Poll.objects.filter(trip_id=trip_id, pk=poll_id).first()
    if poll is None:
        raise AccountError("RESOURCE_NOT_FOUND", "Голосование не найдено", 404)
    return poll


def _can_start(trip_id: UUID, role: str, fixed: bool) -> bool:
    return (
        role == "owner" and not fixed and Place.objects.filter(trip_id=trip_id).exists()
        and not Poll.objects.filter(trip_id=trip_id, closed_at__isnull=True).exists()
    )


def _describe(poll: Poll, user_id: UUID, role: str, fixed: bool) -> dict:
    totals = _totals(poll.id)
    my_votes = dict(Vote.objects.filter(poll=poll, user_id=user_id).values_list("place_id", "choice"))
    entries = PollPlace.objects.filter(poll=poll).order_by("place__created_at", "place_id")
    active = poll.closed_at is None
    return {
        "id": poll.id,
        "started_at": poll.started_at.isoformat(),
        "status": "active" if active else "closed",
        "places": [
            {"place_id": place_id, "title": title, "my_choice": my_votes.get(place_id), **totals[place_id]}
            for place_id, title in entries.values_list("place_id", "place__title")
        ],
        "can_vote": active and not fixed and bool(totals),
        "can_start": _can_start(poll.trip_id, role, fixed),
        "can_close": active and role == "owner",
    }


def latest_poll(trip_id: UUID, user_id: UUID, role: str) -> dict:
    poll = Poll.objects.filter(trip_id=trip_id).first()
    fixed = bool(fixed_ids(trip_id))
    view = _describe(poll, user_id, role, fixed) if poll else None
    return {"poll": view, "can_start": view["can_start"] if view else _can_start(trip_id, role, fixed)}


def start_poll(trip_id: UUID, user_id: UUID, values: object) -> dict:
    if fixed_ids(trip_id):
        raise AccountError("FIXED_CANNOT_START", "Список зафиксирован — новое голосование запустить нельзя", 409)
    if Poll.objects.filter(trip_id=trip_id, closed_at__isnull=True).exists():
        raise AccountError("POLL_ACTIVE", "Голосование уже идёт", 409)
    requested = parse_place_ids(values)
    require_place_ids(trip_id, requested)
    poll = Poll.objects.create(trip_id=trip_id)
    PollPlace.objects.bulk_create([
        PollPlace(trip_id=trip_id, poll_id=poll.id, place_id=place_id) for place_id in requested
    ])
    return _describe(poll, user_id, "owner", False)


def _results(poll: Poll, user_id: UUID, role: str) -> dict:
    view = _describe(poll, user_id, role, bool(fixed_ids(poll.trip_id)))
    voters = {str(place["place_id"]): [] for place in view["places"]}
    rows = Vote.objects.filter(poll=poll).order_by("user__name", "user_id")
    for place_id, voter, name, choice in rows.values_list("place_id", "user_id", "user__name", "choice"):
        voters[str(place_id)].append({"user_id": voter, "name": name, "choice": choice})
    return {"poll": view, "voters_by_place": voters}


def poll_results(trip_id: UUID, poll_id: UUID, user_id: UUID, role: str) -> dict:
    return _results(_poll(trip_id, poll_id), user_id, role)


def close_poll(trip_id: UUID, poll_id: UUID, user_id: UUID) -> dict:
    poll = _poll(trip_id, poll_id)
    if poll.closed_at is None:
        poll.closed_at = timezone.now()
        poll.save(update_fields=["closed_at"])
    return _results(poll, user_id, "owner")


def put_vote(trip_id: UUID, poll_id: UUID, place_id: UUID, user_id: UUID, values: dict) -> dict:
    poll = _poll(trip_id, poll_id)
    if not PollPlace.objects.filter(poll=poll, place_id=place_id).exists():
        raise AccountError("RESOURCE_NOT_FOUND", "Место не найдено", 404)
    if fixed_ids(trip_id):
        raise AccountError("FIXED_CANNOT_VOTE", "Список зафиксирован — голоса менять нельзя", 409)
    if poll.closed_at is not None:
        raise AccountError("POLL_CLOSED", "Голосование завершено", 409)
    choice = values.get("choice")
    if "choice" not in values or choice not in ("for", "against", None):
        raise AccountError("INVALID_INPUT", "Проверьте поля", 400)
    key = {"poll_id": poll.id, "place_id": place_id, "user_id": user_id}
    if choice is None:
        Vote.objects.filter(**key).delete()
    else:
        Vote.objects.update_or_create(**key, defaults={"choice": choice})
    totals = Vote.objects.filter(poll_id=poll.id, place_id=place_id).aggregate(
        for_count=Count("user_id", filter=Q(choice="for")),
        against_count=Count("user_id", filter=Q(choice="against")),
    )
    return {"choice": choice, "totals": totals, "cost": cost_response(trip_id)}


def remove_user_votes(trip_id: UUID, user_id: UUID) -> None:
    Vote.objects.filter(poll__trip_id=trip_id, user_id=user_id).delete()
