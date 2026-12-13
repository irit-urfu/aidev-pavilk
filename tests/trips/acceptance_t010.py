"""DELETE acceptance case to add to discovery with the T-010 red tests."""

from django.conf import settings
from django.test import Client, TestCase

from tests.accounts.test_api import post, register


class TripDeleteAccessTests(TestCase):
    def test_outsider_cannot_delete_trip(self):
        owner = Client(enforce_csrf_checks=True)
        outsider = Client(enforce_csrf_checks=True)
        self.assertEqual(register(owner, email="a@example.test").status_code, 201)
        self.assertEqual(register(outsider, email="g@example.test").status_code, 201)
        created = post(owner, "/api/v1/trips", {"title": "Казань"})
        self.assertEqual(created.status_code, 201)
        trip = created.json()
        path = f"/api/v1/trips/{trip['id']}"
        token = outsider.cookies[settings.CSRF_COOKIE_NAME].value

        response = outsider.delete(path, HTTP_X_CSRFTOKEN=token)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "TRIP_ACCESS_DENIED")
        self.assertEqual(owner.get(path).json(), trip)
