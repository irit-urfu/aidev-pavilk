from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpRequest
from django.middleware.csrf import rotate_token

from . import clock
from .models import Account, LoginAttempts


ATTEMPT_WINDOW = timedelta(minutes=15)
MAX_FAILURES = 5
MAX_EMAIL_LENGTH = 254


class AccountError(Exception):
    def __init__(
        self, code: str, message: str, status: int, fields: dict[str, str] | None = None
    ):
        super().__init__(message)
        self.code = code
        self.status = status
        self.fields = fields


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    domain = email.rpartition("@")[2]
    if len(email) > MAX_EMAIL_LENGTH or "." not in domain or domain.startswith("["):
        raise ValidationError("Некорректная почта")
    validate_email(email)
    return email


def register(values: dict[str, str]) -> Account:
    fields = {}
    email = ""
    try:
        email = normalize_email(values["email"])
    except ValidationError:
        fields["email"] = "Некорректная почта"

    name = values["name"].strip()
    if not name:
        fields["name"] = "Укажите имя"
    elif len(name) > 50:
        fields["name"] = "Слишком длинное значение"

    password = values["password"]
    if len(password) < 8:
        fields["password"] = "Пароль должен быть не короче 8 символов"
    elif len(password) > 72:
        fields["password"] = "Слишком длинное значение"

    if fields:
        raise AccountError("INVALID_INPUT", "Проверьте поля", 400, fields)

    account, created = Account.objects.get_or_create(
        email=email,
        defaults={"name": name, "password_hash": lambda: make_password(password)},
    )
    if not created:
        raise AccountError("EMAIL_TAKEN", "Почта уже зарегистрирована", 409)
    return account


def authenticate(email_input: str, password: str) -> Account:
    bad_credentials = AccountError("BAD_CREDENTIALS", "Неверная почта или пароль", 401)
    try:
        email = normalize_email(email_input)
    except ValidationError:
        raise bad_credentials from None

    with transaction.atomic():
        attempts, _ = LoginAttempts.objects.select_for_update().get_or_create(email=email)
        now = clock.now()
        if attempts.blocked_until and now < attempts.blocked_until:
            raise AccountError(
                "LOGIN_LIMIT", "Слишком много попыток входа. Попробуйте через 15 минут", 429
            )

        account = Account.objects.filter(email=email).first()
        candidate = password if len(password) <= 72 else ""
        if account is None:
            make_password(candidate)
        elif check_password(candidate, account.password_hash):
            attempts.delete()
            return account

        failures = [failure for failure in attempts.failure_times if failure > now - ATTEMPT_WINDOW]
        failures.append(now)
        attempts.failure_times = failures
        attempts.blocked_until = now + ATTEMPT_WINDOW if len(failures) >= MAX_FAILURES else None
        attempts.save(update_fields=["failure_times", "blocked_until"])

    raise bad_credentials


def start_session(request: HttpRequest, account: Account) -> None:
    request.session.flush()
    request.session["account_id"] = str(account.id)
    record_activity(request)
    rotate_token(request)


def require_user(request: HttpRequest) -> UUID:
    account_id = request.session.get("account_id")
    last_activity = request.session.get("last_activity_at")
    if account_id and last_activity:
        expires_at = datetime.fromisoformat(last_activity) + timedelta(
            seconds=settings.SESSION_COOKIE_AGE
        )
        if clock.now() < expires_at:
            return UUID(account_id)
        request.session.flush()
    raise AccountError("AUTH_REQUIRED", "Войдите снова", 401)


def record_activity(request: HttpRequest) -> None:
    request.session["last_activity_at"] = clock.now().isoformat()
