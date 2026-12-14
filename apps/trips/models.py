from secrets import token_urlsafe
from uuid import uuid4

from django.db import models
from django.db.models import F, Q


class Currency(models.TextChoices):
    RUB = "RUB", "₽"
    USD = "USD", "$"
    EUR = "EUR", "€"


class Role(models.TextChoices):
    OWNER = "owner", "Владелец"
    COMPANION = "companion", "Участник"


class Status(models.TextChoices):
    ACTIVE = "active"
    LEFT = "left"
    EXCLUDED = "excluded"


def new_invite_token() -> str:
    return token_urlsafe(32)


class Trip(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    title = models.CharField(max_length=100)
    start_date = models.DateField(null=True)
    end_date = models.DateField(null=True)
    destination = models.TextField(null=True)
    currency = models.CharField(max_length=3, choices=Currency, default=Currency.RUB)
    created_at = models.DateTimeField(auto_now_add=True)
    invite_token = models.CharField(max_length=43, unique=True, default=new_invite_token)

    class Meta:
        db_table = "trip"
        constraints = [
            models.CheckConstraint(
                condition=Q(start_date__isnull=True) | Q(end_date__isnull=True)
                | Q(end_date__gte=F("start_date")),
                name="trip_dates_in_order",
            ),
            models.CheckConstraint(
                condition=Q(currency__in=Currency.values), name="trip_valid_currency"
            ),
        ]


class Membership(models.Model):
    pk = models.CompositePrimaryKey("trip_id", "user_id")
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE)
    user = models.ForeignKey("accounts.Account", on_delete=models.CASCADE)
    role = models.CharField(max_length=9, choices=Role)
    status = models.CharField(max_length=8, choices=Status, default=Status.ACTIVE)

    class Meta:
        db_table = "membership"
        indexes = [models.Index(fields=["user", "status"], name="membership_user_status")]
        constraints = [
            models.UniqueConstraint(
                fields=["trip"], condition=Q(role=Role.OWNER), name="membership_one_owner"
            ),
            models.CheckConstraint(
                condition=Q(role__in=Role.values, status__in=Status.values)
                & (Q(role=Role.COMPANION) | Q(status=Status.ACTIVE)),
                name="membership_valid_state",
            ),
        ]
