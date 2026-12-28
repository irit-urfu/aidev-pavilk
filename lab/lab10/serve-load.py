"""Loopback WSGI runner for the isolated Lab 10 benchmark (not a public server)."""
import os
from pathlib import Path
import sys

from waitress import serve

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
if (
    os.getenv("PGHOST") != "127.0.0.1"
    or os.getenv("PGDATABASE") != "trip_planner_lab10"
    or not os.getenv("LAB10_LOAD_DATA")
):
    raise SystemExit("Use the isolated benchmark database and fixture file")
port = int(sys.argv[1]) if len(sys.argv) > 1 else 58010
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.conf import settings
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.wsgi import get_wsgi_application

settings.DATABASES["default"]["CONN_MAX_AGE"] = 60
app = StaticFilesHandler(get_wsgi_application())
serve(app, host="127.0.0.1", port=port, threads=16, connection_limit=200, backlog=256)
