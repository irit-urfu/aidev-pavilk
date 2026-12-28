import logging
import re
from urllib.parse import unquote

from django.apps import AppConfig


TOKEN_IN_ADDRESS = re.compile(r"(/invitations/|[?&]invite=)[^/?#&\s\"']+")
ESCAPE_CONTROL = str.maketrans({
    code: chr(code).encode("unicode_escape").decode("ascii")
    for code in (*range(32), *range(127, 160), 0x2028, 0x2029)
})


def _redact(value):
    if isinstance(value, str):
        decoded = unquote(value)
        redacted, count = TOKEN_IN_ADDRESS.subn(r"\1[redacted]", decoded)
        if count:
            return redacted.translate(ESCAPE_CONTROL)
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
