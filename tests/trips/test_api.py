from datetime import UTC, datetime
from uuid import UUID

from django.apps import apps
from django.conf import settings
from django.db import connection
from django.test import Client, TestCase
from django.utils.dateparse import parse_datetime

from tests.accounts.test_api import register


TRIPS = "/api/v1/trips"


class TripApiTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        response = register(self.client, email="a@example.test", name="Анна")
        self.assertEqual(response.status_code, 201)
        self.owner_id = response.json()["id"]

    def write(self, method, path, fields, *, client=None):
        client = self.client if client is None else client
        token = client.cookies[settings.CSRF_COOKIE_NAME].value
        return getattr(client, method)(
            path, fields, content_type="application/json", HTTP_X_CSRFTOKEN=token
        )

    def create_trip(self, **fields):
        response = self.write("post", TRIPS, {"title": "Казань"} | fields)
        self.assertEqual(response.status_code, 201)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def list_trips(self, client=None):
        response = (client or self.client).get(TRIPS)
        self.assertEqual(response.status_code, 200)
        return response.json()["trips"]

    def assert_patch_result(self, response, expected_trip):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "trip": expected_trip,
            "cost": {
                "currency": expected_trip["currency"],
                "basis": "all",
                "per_person": 0,
                "per_group": 0,
                "participant_count": 1,
                "unpriced_count": 0,
                "places": [],
            },
        })

    def test_create_trip_defaults_and_owner_role(self):
        trip = self.create_trip(title="  Казань  ")

        self.assertEqual(trip["title"], "Казань")
        self.assertEqual(trip["role"], "owner")
        self.assertEqual(trip["currency"], "RUB")
        self.assertIsNone(trip["start_date"])
        self.assertIsNone(trip["end_date"])
        self.assertIsNone(trip["destination"])
        self.assertFalse(trip["is_fixed"])
        self.assertEqual(self.list_trips(), [trip])
        trip_id = UUID(trip["id"])
        created_at = parse_datetime(trip["created_at"])
        self.assertIsNotNone(created_at)
        self.assertEqual(created_at.utcoffset(), UTC.utcoffset(None))
        trip_model = apps.get_model("trips", "Trip")
        membership_model = apps.get_model("trips", "Membership")
        stored_trip = trip_model.objects.get(pk=trip_id)
        self.assertEqual(stored_trip.created_at, created_at)
        memberships = membership_model.objects.filter(trip_id=trip_id)
        self.assertEqual(
            list(memberships.values_list("user_id", "role", "status")),
            [(UUID(self.owner_id), "owner", "active")],
        )

    def test_list_orders_own_trips_newest_first_and_hides_them_from_others(self):
        second = self.create_trip(
            title="Пермь", destination="Пермь", currency="EUR",
            start_date="2027-01-10", end_date="2027-01-12",
        )
        first = self.create_trip(start_date="2026-12-01", end_date="2026-12-05")
        newer = datetime(2026, 10, 20, tzinfo=UTC)
        older = datetime(2026, 10, 1, tzinfo=UTC)
        trip_model = apps.get_model("trips", "Trip")
        trip_model.objects.filter(pk=second["id"]).update(created_at=newer)
        trip_model.objects.filter(pk=first["id"]).update(created_at=older)
        outsider = Client(enforce_csrf_checks=True)
        self.assertEqual(register(outsider, email="g@example.test").status_code, 201)

        trips = self.list_trips()
        self.assertEqual(len(trips), 2)
        for listed, original, created_at in zip(trips, (second, first), (newer, older), strict=True):
            self.assertEqual(parse_datetime(listed["created_at"]), created_at)
            self.assertEqual(listed, original | {"created_at": listed["created_at"]})
        self.assertEqual(second["start_date"], "2027-01-10")
        self.assertEqual(second["end_date"], "2027-01-12")
        self.assertEqual(second["destination"], "Пермь")
        self.assertEqual(second["currency"], "EUR")
        self.assertEqual(self.list_trips(outsider), [])

    def test_create_enforces_title_boundaries_without_creating_invalid_trips(self):
        for fields, message in (
            ({}, "Укажите название"),
            ({"title": ""}, "Укажите название"),
            ({"title": "  "}, "Укажите название"),
            ({"title": "А" * 101}, "Слишком длинное значение"),
        ):
            with self.subTest(length=len(fields["title"]) if "title" in fields else None):
                response = self.write("post", TRIPS, fields)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "INVALID_INPUT")
                self.assertEqual(response.json()["error"]["fields"]["title"], message)
        self.assertEqual(self.list_trips(), [])
        self.assertEqual(self.create_trip(title=" " + "А" * 100 + " ")["title"], "А" * 100)

    def test_create_rejects_reversed_dates_and_unknown_currency(self):
        for fields, field in (
            ({"start_date": "2026-12-05", "end_date": "2026-12-01"}, "end_date"),
            ({"currency": "GBP"}, "currency"),
        ):
            with self.subTest(field=field):
                response = self.write("post", TRIPS, {"title": "Казань"} | fields)
                self.assertEqual(response.status_code, 400)
                error = response.json()["error"]
                self.assertEqual(error["code"], "INVALID_INPUT")
                self.assertIn(field, error["fields"])
                if field == "end_date":
                    self.assertEqual(error["fields"][field], "Дата окончания раньше даты начала")
        self.assertEqual(self.list_trips(), [])

    def test_patch_rejects_dates_against_existing_values_and_accepts_equal_dates(self):
        trip = self.create_trip(
            destination="Казань", start_date="2026-12-01", end_date="2026-12-05"
        )
        path = f"{TRIPS}/{trip['id']}"
        invalid = self.write("patch", path, {"start_date": "2026-12-06"})
        self.assertEqual(invalid.status_code, 400)
        error = invalid.json()["error"]
        self.assertEqual(error["code"], "INVALID_INPUT")
        self.assertIn("Дата окончания раньше даты начала", error["fields"].values())
        self.assertEqual(self.client.get(path).json(), trip)

        fields = {"end_date": "2026-12-01", "destination": "Казань и Свияжск", "currency": "USD"}
        updated = self.write("patch", path, fields)
        self.assert_patch_result(updated, trip | fields)
        self.assertEqual(self.client.get(path).json(), trip | fields)

    def test_patch_can_clear_optional_values_and_rejects_empty_title(self):
        trip = self.create_trip(destination="Казань", start_date="2026-12-01")
        path = f"{TRIPS}/{trip['id']}"
        invalid = self.write("patch", path, {"title": " ", "destination": None})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.json()["error"]["fields"]["title"], "Укажите название")
        self.assertEqual(self.client.get(path).json(), trip)

        cleared = {"destination": None, "start_date": None}
        updated = self.write("patch", path, cleared)
        self.assert_patch_result(updated, trip | cleared)
        self.assertEqual(self.client.get(path).json(), trip | cleared)

    def test_patch_enforces_title_length_boundary(self):
        trip = self.create_trip()
        path = f"{TRIPS}/{trip['id']}"
        invalid = self.write("patch", path, {"title": "А" * 101})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(
            invalid.json()["error"]["fields"]["title"], "Слишком длинное значение"
        )
        self.assertEqual(self.client.get(path).json(), trip)

        title = "А" * 100
        updated = self.write("patch", path, {"title": title})
        self.assert_patch_result(updated, trip | {"title": title})
        self.assertEqual(self.client.get(path).json(), trip | {"title": title})

    def test_guest_cannot_create_trip_with_valid_csrf(self):
        guest = Client(enforce_csrf_checks=True)
        guest.get("/")
        response = self.write("post", TRIPS, {"title": "Казань"}, client=guest)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTH_REQUIRED")
        trip_model = apps.get_model("trips", "Trip")
        self.assertFalse(trip_model.objects.exists())

    def test_guest_cannot_patch_trip_with_valid_csrf(self):
        trip = self.create_trip()
        path = f"{TRIPS}/{trip['id']}"
        guest = Client(enforce_csrf_checks=True)
        guest.get("/")
        response = self.write("patch", path, {"title": "Псков"}, client=guest)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTH_REQUIRED")
        self.assertEqual(self.client.get(path).json(), trip)

    def test_create_rolls_back_trip_if_owner_membership_write_fails(self):
        attempted_membership = False

        def fail_membership_insert(execute, sql, params, many, context):
            nonlocal attempted_membership
            if sql.lstrip().upper().startswith('INSERT INTO "MEMBERSHIP"'):
                attempted_membership = True
                trip_model = apps.get_model("trips", "Trip")
                self.assertTrue(trip_model.objects.filter(title="Казань").exists())
                raise RuntimeError("Synthetic failure writing owner membership")
            return execute(sql, params, many, context)

        self.client.raise_request_exception = False
        with connection.execute_wrapper(fail_membership_insert):
            response = self.write("post", TRIPS, {"title": "Казань"})

        self.assertEqual(response.status_code, 500)
        self.assertTrue(attempted_membership)
        self.assertEqual(response.json()["error"]["code"], "INTERNAL_ERROR")
        trip_model = apps.get_model("trips", "Trip")
        membership_model = apps.get_model("trips", "Membership")
        self.assertFalse(trip_model.objects.exists())
        self.assertFalse(membership_model.objects.exists())
        self.assertEqual(self.list_trips(), [])

    def test_outsider_cannot_read_or_mutate_trip(self):
        trip = self.create_trip()
        path = f"{TRIPS}/{trip['id']}"
        outsider = Client(enforce_csrf_checks=True)
        self.assertEqual(register(outsider, email="g@example.test").status_code, 201)

        for response in (
            outsider.get(path),
            self.write("patch", path, {"title": "Псков"}, client=outsider),
        ):
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json(), {
                "error": {"code": "TRIP_ACCESS_DENIED", "message": "У вас нет доступа к поездке"},
            })
        self.assertEqual(self.client.get(path).json(), trip)
        trip_model = apps.get_model("trips", "Trip")
        self.assertEqual(trip_model.objects.get(pk=trip["id"]).title, trip["title"])
