import json
import os
import secrets
import string
from pathlib import Path

from django.contrib.auth.hashers import make_password
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone

from apps.accounts.models import Account
from apps.places.models import Place
from apps.trips.models import Membership, Trip
from apps.voting.models import Poll, PollPlace


if (
    os.environ.get("PGHOST") != "127.0.0.1"
    or os.environ.get("PGDATABASE") != "trip_planner_lab10"
    or os.environ.get("TRIP_PLANNER_DEBUG") != "1"
    or not os.environ.get("LAB10_LOAD_DATA")
):
    raise RuntimeError("Use a dedicated, local lab10 database and an explicit fixture path")
if Account.objects.exists() or Trip.objects.exists():
    raise RuntimeError("Use a newly created, empty test database")

digest = make_password(secrets.token_urlsafe())
accounts = Account.objects.bulk_create([
    Account(email=f"vu-{index}@example.test", name=f"Участник {index}", password_hash=digest)
    for index in range(1000)
])
main = Trip.objects.create(title="Казань")
Membership.objects.bulk_create([
    Membership(trip=main, user=account, role="owner" if index == 0 else "companion")
    for index, account in enumerate(accounts[:30])
])
main_places = Place.objects.bulk_create([
    Place(trip=main, author=accounts[0], title=f"Место {index}", price=500)
    for index in range(100)
])
poll = Poll.objects.create(trip=main)
PollPlace.objects.create(trip=main, poll=poll, place=main_places[0])


def credentials(account):
    session = SessionStore()
    session["account_id"] = str(account.id)
    session["last_activity_at"] = timezone.now().isoformat()
    session.create()
    return {
        "session": session.session_key,
        "csrf": "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32)),
    }


vu = []
for index in range(101):
    owner = accounts[index % 30]
    trip = Trip.objects.create(title=f"Поездка ВП {index}")
    Membership.objects.create(trip=trip, user=owner, role="owner")
    vu.append({"trip": str(trip.id), **credentials(owner)})

fix_trip = Trip.objects.create(title="Фиксация ВП")
Membership.objects.create(trip=fix_trip, user=accounts[0], role="owner")
fix_place = Place.objects.create(trip=fix_trip, author=accounts[0], title="Кремль", price=500)

Path(os.environ["LAB10_LOAD_DATA"]).write_text(json.dumps({
    "main": str(main.id), "poll": str(poll.id), "votePlace": str(main_places[0].id),
    "vu": vu, "fix": {
        "trip": str(fix_trip.id), "place": str(fix_place.id), **credentials(accounts[0]),
    },
}), encoding="utf-8")
print("Prepared 1000 test accounts, 100 places, 30 active memberships and 101 indexed write-trip fixtures")
