import logging
import re

from django.apps import AppConfig


TOKEN_IN_ADDRESS = re.compile(r"(/invitations/|[?&]invite=)[^/?#&\s\"']+")


def _redact(value):
    if isinstance(value, str):
        return TOKEN_IN_ADDRESS.sub(r"\1[redacted]", value)
    return value


class InvitationLogFilter(logging.Filter):
    def filter(self, record):
        record.msg = _redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_redact(argument) for argument in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: _redact(value) for key, value in record.args.items()}
        return True


class TripsConfig(AppConfig):
    name = "apps.trips"

    def ready(self):
        filter_ = InvitationLogFilter()
        for name in ("django.server", "django.request", "django.security.csrf"):
            logging.getLogger(name).addFilter(filter_)
