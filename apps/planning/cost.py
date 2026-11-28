"""Server-side trip cost calculation for the planning module."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

Currency = Literal["RUB", "USD", "EUR"]


@dataclass(frozen=True, slots=True)
class PlaceForCost:
    id: UUID
    title: str
    price: int | None


@dataclass(frozen=True, slots=True)
class Cost:
    currency: Currency
    basis: Literal["fixed", "all"]
    per_person: int
    per_group: int
    participant_count: int
    unpriced_count: int
    places: tuple[PlaceForCost, ...]


def calculate_cost(
    *,
    currency: Currency,
    places: tuple[PlaceForCost, ...],
    fixed_ids: frozenset[UUID],
    active_count: int,
) -> Cost:
    """Calculate cost from one consistent view of a trip."""
    if fixed_ids:
        basis = "fixed"
        selected_places = tuple(place for place in places if place.id in fixed_ids)
    else:
        basis = "all"
        selected_places = places

    per_person = 0
    unpriced_count = 0
    for place in selected_places:
        if place.price is None:
            unpriced_count += 1
        else:
            per_person += place.price

    return Cost(
        currency=currency,
        basis=basis,
        per_person=per_person,
        per_group=per_person * active_count,
        participant_count=active_count,
        unpriced_count=unpriced_count,
        places=selected_places,
    )
