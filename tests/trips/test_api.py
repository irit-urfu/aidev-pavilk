from django.conf import settings
from django.test import Client, TestCase

from tests.accounts.test_api import register


TRIPS = "/api/v1/trips"


class TripApiTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        response = register(self.client, email="a@example.test", name="Анна")
        self.assertEqual(response.status_code, 201)

    def write(self, method, path, fields):
        token = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        return getattr(self.client, method)(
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

    def test_list_orders_own_trips_newest_first_and_hides_them_from_others(self):
        first = self.create_trip(start_date="2026-12-01", end_date="2026-12-05")
        second = self.create_trip(
            title="Пермь", destination="Пермь", currency="EUR",
            start_date="2027-01-10", end_date="2027-01-12",
        )
        outsider = Client(enforce_csrf_checks=True)
        self.assertEqual(register(outsider, email="g@example.test").status_code, 201)

        self.assertEqual(self.list_trips(), [second, first])
        self.assertEqual(second["start_date"], "2027-01-10")
        self.assertEqual(second["end_date"], "2027-01-12")
        self.assertEqual(second["destination"], "Пермь")
        self.assertEqual(second["currency"], "EUR")
        self.assertEqual(self.list_trips(outsider), [])

    def test_create_enforces_title_boundaries_without_creating_invalid_trips(self):
        for title, message in (
            ("  ", "Укажите название"),
            ("А" * 101, "Слишком длинное значение"),
        ):
            with self.subTest(length=len(title)):
                response = self.write("post", TRIPS, {"title": title})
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
        self.assertEqual(invalid.json()["error"]["code"], "INVALID_INPUT")
        self.assertEqual(self.client.get(path).json(), trip)

        fields = {"end_date": "2026-12-01", "destination": "Казань и Свияжск"}
        updated = self.write("patch", path, fields)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["trip"], trip | fields)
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
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["trip"], trip | cleared)

    def test_outsider_cannot_read_or_mutate_trip(self):
        trip = self.create_trip()
        path = f"{TRIPS}/{trip['id']}"
        outsider = Client(enforce_csrf_checks=True)
        self.assertEqual(register(outsider, email="g@example.test").status_code, 201)
        token = outsider.cookies[settings.CSRF_COOKIE_NAME].value

        for response in (
            outsider.get(path),
            outsider.patch(
                path, {"title": "Псков"}, content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            ),
            outsider.delete(path, HTTP_X_CSRFTOKEN=token),
        ):
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "TRIP_ACCESS_DENIED")
        self.assertEqual(self.client.get(path).json(), trip)
