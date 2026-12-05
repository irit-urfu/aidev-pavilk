"""Прикладные проверки мест."""


def validate_title(title: str) -> str:
    """Вернуть название после проверки по ФТ-58."""
    title = title.strip()
    if not title:
        raise ValueError("Укажите название")
    if len(title) > 100:
        raise ValueError("Слишком длинное значение")
    return title
