"""Прикладные проверки мест."""

from uuid import UUID

from apps.accounts.services import AccountError

from .models import Place


def validate_title(title: str) -> str:
    """Вернуть название после проверки по ФТ-58."""
    title = title.strip()
    if not title:
        raise ValueError("Укажите название")
    if len(title) > 100:
        raise ValueError("Слишком длинное значение")
    return title


def read_places(trip_id: UUID):
    return Place.objects.filter(trip_id=trip_id).select_related("author")


def read_place(trip_id: UUID, place_id: UUID) -> Place:
    place = read_places(trip_id).filter(pk=place_id).first()
    if place is None:
        raise AccountError("RESOURCE_NOT_FOUND", "Место не найдено", 404)
    return place


def describe_place(place: Place, user_id: UUID, role: str, fixed: set[UUID]) -> dict:
    return {
        "id": place.id,
        "title": place.title,
        "description": place.description,
        "price": place.price,
        "author_id": place.author_id,
        "author_name": place.author.name,
        "created_at": place.created_at.isoformat(),
        "in_fixed_list": place.id in fixed,
        "can_edit": role == "owner" or place.author_id == user_id,
    }


def _require_editor(place: Place, user_id: UUID, role: str) -> None:
    if role != "owner" and place.author_id != user_id:
        raise AccountError(
            "PLACE_EDIT_FORBIDDEN", "Это может сделать только автор места или владелец поездки", 403,
        )


def _text(value: object) -> str:
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("Некорректное значение")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Некорректное значение") from None
    return value


def _place_fields(values: dict, *, creating: bool) -> dict:
    fields, errors = {}, {}
    if creating or "title" in values:
        title = values.get("title")
        try:
            fields["title"] = validate_title(_text(title) if title is not None else "")
        except ValueError as error:
            errors["title"] = str(error)
    if "description" in values:
        try:
            description = values["description"]
            fields["description"] = None if description is None else _text(description)
            if fields["description"] and len(fields["description"]) > 2000:
                errors["description"] = "Слишком длинное значение"
        except ValueError as error:
            errors["description"] = str(error)
    if "price" in values:
        price = values["price"]
        if price is None or (type(price) is int and 0 <= price <= 10000000):
            fields["price"] = price
        else:
            errors["price"] = "Цена — целое число от 0 до 10 000 000"
    if errors:
        raise AccountError("INVALID_INPUT", "Проверьте поля", 400, errors)
    return fields


def add_place(trip_id: UUID, user_id: UUID, values: dict) -> Place:
    fields = _place_fields(values, creating=True)
    if Place.objects.filter(trip_id=trip_id).count() >= 100:
        raise AccountError("PLACE_LIMIT", "В поездке уже 100 мест — это максимум", 409)
    return Place.objects.create(trip_id=trip_id, author_id=user_id, **fields)


def update_place(place: Place, user_id: UUID, role: str, values: dict) -> Place:
    _require_editor(place, user_id, role)
    changes = _place_fields(values, creating=False)
    for name, value in changes.items():
        setattr(place, name, value)
    if changes:
        place.save(update_fields=changes.keys())
    return place


def delete_place(place: Place, user_id: UUID, role: str) -> None:
    _require_editor(place, user_id, role)
    place.delete()
