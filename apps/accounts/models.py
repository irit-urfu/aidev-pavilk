from uuid import uuid4

from django.contrib.postgres.fields import ArrayField
from django.db import models


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    email = models.EmailField(unique=True)
    password_hash = models.CharField(max_length=128)
    name = models.CharField(max_length=50)

    class Meta:
        db_table = "account"


class LoginAttempts(models.Model):
    email = models.EmailField(primary_key=True)
    failure_times = ArrayField(models.DateTimeField(), size=5, default=list, blank=True)
    blocked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "login_attempts"
