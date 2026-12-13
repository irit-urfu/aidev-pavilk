from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from apps.accounts.models import Account
from apps.trips.models import Membership, Trip
from tests.accounts.test_api import LOGIN, LOGOUT, PASSWORD, TRIPS, post, register


class MembershipFixtures:
    def setUp(self):
        super().setUp()
        self.owner, self.owner_id = self.account("anna", "Анна")
        self.companion, self.companion_id = self.account("boris", "Борис")
        self.trip = self.create_trip(
            self.owner, "Казань", start_date="2026-12-01", end_date="2026-12-05",
            destination="Казань и Свияжск",
        )
        self.trip_id = self.trip["id"]
        self.detail = f"{TRIPS}/{self.trip_id}"
        self.members = self.detail + "/members"
        self.invitation = self.detail + "/invitation"
        self.token = Trip.objects.get(pk=self.trip_id).invite_token
        self.preview = f"/api/v1/invitations/{self.token}"
        self.join = self.preview + "/join"
        self.leave = self.members + "/self/leave"

    def account(self, local_part, name):
        client = Client(enforce_csrf_checks=True)
        response = register(client, email=f"{local_part}@example.test", name=name)
        self.assertEqual(response.status_code, 201)
        return client, response.json()["id"]

    def create_trip(self, client, title, **fields):
        response = post(client, TRIPS, {"title": title} | fields)
        self.assertEqual(response.status_code, 201)
        return response.json()

    def membership(self, user_id, status="active"):
        return Membership.objects.create(
            trip_id=self.trip_id, user_id=user_id, role="companion", status=status,
        )

    def active_count(self):
        return Membership.objects.filter(trip_id=self.trip_id, status="active").count()

    def membership_snapshot(self):
        return list(
            Membership.objects.order_by("trip_id", "user_id")
            .values_list("trip_id", "user_id", "role", "status")
        )

    def fill_to(self, count):
        accounts = Account.objects.bulk_create([
            Account(email=f"fixture-{number}@example.test", name=f"Попутчик {number}", password_hash="")
            for number in range(count - self.active_count())
        ])
        Membership.objects.bulk_create([
            Membership(trip_id=self.trip_id, user_id=account.id, role="companion", status="active")
            for account in accounts
        ])

    def assert_code(self, response, status, code, message=None):
        self.assertEqual(response.status_code, status)
        self.assertIn("no-store", response.headers["Cache-Control"])
        payload = response.json()
        self.assertEqual(set(payload), {"error"})
        error = payload["error"]
        self.assertEqual(set(error), {"code", "message"})
        self.assertEqual(error["code"], code)
        if message is not None:
            self.assertEqual(error["message"], message)

    def assert_joined(self, response, role="companion", *, already=False):
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.json(), {
            "trip_id": self.trip_id, "role": role, "already_member": already,
        })


class MembershipApiTests(MembershipFixtures, TestCase):
    def test_owner_invitation_is_stable_and_companion_cannot_read_it(self):
        first = self.owner.get(self.invitation)
        self.assertEqual(first.status_code, 200)
        self.assertIn("no-store", first.headers["Cache-Control"])
        self.assertEqual(set(first.json()), {"invite_url"})
        invite_url = urlsplit(first.json()["invite_url"])
        request_origin = urlsplit(first.wsgi_request.build_absolute_uri("/"))
        if invite_url.scheme or invite_url.netloc:
            self.assertEqual((invite_url.scheme, invite_url.netloc), (
                request_origin.scheme, request_origin.netloc,
            ))
        self.assertEqual(invite_url.path, f"/invitations/{self.token}")
        self.assertFalse(invite_url.query)
        self.assertFalse(invite_url.fragment)
        with patch("apps.accounts.clock.now", return_value=timezone.now() + timedelta(days=1)):
            later = self.owner.get(self.invitation)
        self.assertEqual(later.status_code, 200)
        self.assertEqual(later.json(), first.json())
        self.membership(self.companion_id)
        self.assert_code(self.companion.get(self.invitation), 403, "OWNER_REQUIRED")

    def test_public_invitation_shows_title_only_and_only_post_can_join(self):
        guest = Client(enforce_csrf_checks=True)
        response = guest.get(self.preview)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.json(), {"title": "Казань"})
        self.assert_code(post(guest, self.join), 401, "AUTH_REQUIRED")
        self.assert_code(self.companion.post(self.join), 403, "CSRF_FAILED")
        self.assertEqual(self.companion.get(self.preview).status_code, 200)
        self.assertEqual(self.active_count(), 1)

    def test_guest_invitation_page_does_not_reveal_trip_details_or_join_on_get(self):
        page = Client().get(f"/invitations/{self.token}")
        self.assertContains(page, "Вас зовут в поездку")
        self.assertContains(page, "Казань")
        self.assertContains(page, "Войти")
        self.assertContains(page, "Зарегистрироваться")
        self.assertNotContains(page, "Казань и Свияжск")
        self.assertIn("no-store", page.headers["Cache-Control"])
        self.assertEqual(self.active_count(), 1)

    def test_authenticated_invitation_reads_leave_memberships_unchanged(self):
        before = self.membership_snapshot()
        responses = (
            self.companion.get(self.preview),
            self.companion.get(f"/invitations/{self.token}"),
            self.companion.get(self.join),
        )
        for response, status in zip(responses, (200, 200, 405), strict=True):
            with self.subTest(path=response.wsgi_request.path):
                self.assertEqual(response.status_code, status)
                self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(responses[0].json(), {"title": "Казань"})
        self.assertEqual(self.membership_snapshot(), before)

    def test_register_and_login_can_continue_joining_without_duplicating_membership(self):
        visitor = Client(enforce_csrf_checks=True)
        self.assertEqual(visitor.get(self.preview).status_code, 200)
        response = register(visitor, email="dima@example.test", name="Дима")
        self.assertEqual(response.status_code, 201)
        self.assert_joined(post(visitor, self.join))
        self.assertEqual(post(visitor, LOGOUT).status_code, 204)
        self.assertEqual(
            post(visitor, LOGIN, {"email": "dima@example.test", "password": PASSWORD}).status_code,
            200,
        )
        self.assert_joined(post(visitor, self.join), already=True)
        self.assert_joined(post(self.owner, self.join), "owner", already=True)
        self.assertEqual(post(self.companion, LOGOUT).status_code, 204)
        self.assertEqual(post(self.companion, LOGIN, {
            "email": "boris@example.test", "password": PASSWORD,
        }).status_code, 200)
        self.assertFalse(Membership.objects.filter(
            trip_id=self.trip_id, user_id=self.companion_id,
        ).exists())
        self.assert_joined(post(self.companion, self.join))
        self.assertEqual(self.active_count(), 3)

    def test_join_and_leave_change_mixed_role_list_and_leave_can_be_reversed(self):
        own = self.create_trip(self.companion, "Псков")
        self.create_trip(self.owner, "Сочи")
        Trip.objects.filter(pk=own["id"]).update(created_at=datetime(2026, 10, 20, tzinfo=UTC))
        Trip.objects.filter(pk=self.trip_id).update(created_at=datetime(2026, 10, 1, tzinfo=UTC))
        self.assert_joined(post(self.companion, self.join))
        active = Membership.objects.get(trip_id=self.trip_id, user_id=self.companion_id)
        rows = self.companion.get(TRIPS).json()["trips"]
        self.assertEqual([(row["title"], row["role"]) for row in rows], [
            ("Псков", "owner"), ("Казань", "companion"),
        ])
        self.assertEqual((rows[1]["start_date"], rows[1]["end_date"]), ("2026-12-01", "2026-12-05"))
        left = post(self.companion, self.leave)
        self.assertEqual(left.status_code, 204)
        self.assertFalse(left.content)
        active.refresh_from_db()
        self.assertEqual(active.status, "left")
        self.assertEqual([row["id"] for row in self.companion.get(TRIPS).json()["trips"]], [own["id"]])
        self.assert_code(self.companion.get(self.members), 403, "TRIP_ACCESS_DENIED")
        self.assert_joined(post(self.companion, self.join))
        active.refresh_from_db()
        self.assertEqual(active.status, "active")

    def test_only_active_members_can_read_member_list_with_owner_first(self):
        self.membership(self.companion_id)
        _, alex_id = self.account("alex", "Александр")
        self.membership(alex_id)
        outsider, _ = self.account("gleb", "Глеб")
        response = self.companion.get(self.members)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.json(), {"members": [
            {"user_id": self.owner_id, "name": "Анна", "role": "owner"},
            {"user_id": alex_id, "name": "Александр", "role": "companion"},
            {"user_id": self.companion_id, "name": "Борис", "role": "companion"},
        ]})
        self.assert_code(Client().get(self.members), 401, "AUTH_REQUIRED")
        self.assert_code(outsider.get(self.members), 403, "TRIP_ACCESS_DENIED")

    def test_thirtieth_can_join_next_account_stays_signed_in_and_repeat_works_when_full(self):
        _, left_id = self.account("left", "Вера")
        _, excluded_id = self.account("excluded", "Александр")
        self.membership(left_id, status="left")
        self.membership(excluded_id, status="excluded")
        self.fill_to(29)
        self.assert_joined(post(self.companion, self.join))
        self.assertEqual(self.active_count(), 30)
        visitor, visitor_id = self.account("dima", "Дима")
        self.assert_code(post(visitor, self.join), 409, "TRIP_FULL", "Поездка заполнена")
        self.assertEqual(visitor.get(TRIPS).json(), {"trips": []})
        self.assertTrue(Account.objects.filter(pk=visitor_id).exists())
        self.assertFalse(Membership.objects.filter(trip_id=self.trip_id, user_id=visitor_id).exists())
        self.assert_joined(post(self.companion, self.join), already=True)
        self.assert_joined(post(self.owner, self.join), "owner", already=True)
        self.assertEqual(self.active_count(), 30)
        self.assertEqual(Membership.objects.filter(trip_id=self.trip_id).count(), 32)

    def test_owner_excludes_once_and_excluded_user_cannot_return_or_read(self):
        Trip.objects.filter(pk=self.trip_id).update(currency="EUR")
        self.membership(self.companion_id)
        _, vera_id = self.account("vera", "Вера")
        exclude = f"{self.members}/{self.companion_id}/exclude"
        expected = {
            "members": [{"user_id": self.owner_id, "name": "Анна", "role": "owner"}],
            "cost": {
                "currency": "EUR", "basis": "all", "per_person": 0, "per_group": 0,
                "participant_count": 1, "unpriced_count": 0, "places": [],
            },
        }
        response = post(self.owner, exclude)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        self.membership(vera_id)
        repeated = post(self.owner, exclude)
        self.assertEqual(repeated.status_code, 200)
        expected["members"].append({"user_id": vera_id, "name": "Вера", "role": "companion"})
        expected["cost"]["participant_count"] = 2
        self.assertEqual(repeated.json(), expected)
        self.assert_code(
            post(self.companion, self.join), 403, "MEMBER_EXCLUDED", "Вы исключены из поездки",
        )
        self.assert_code(self.companion.get(self.members), 403, "TRIP_ACCESS_DENIED")
        self.assert_code(self.companion.get(self.detail), 403, "TRIP_ACCESS_DENIED")
        self.assertEqual(self.companion.get(TRIPS).json(), {"trips": []})
        self.assertEqual(
            Membership.objects.get(trip_id=self.trip_id, user_id=self.companion_id).status,
            "excluded",
        )

    def test_forbidden_or_unknown_member_changes_leave_memberships_unchanged(self):
        self.membership(self.companion_id)
        _, vera_id = self.account("vera", "Вера")
        self.membership(vera_id)
        owner_exclude = f"{self.members}/{self.owner_id}/exclude"
        companion_exclude = f"{self.members}/{self.companion_id}/exclude"
        outsider, outsider_id = self.account("gleb", "Глеб")
        other_trip = self.create_trip(outsider, "Сочи")
        before = self.membership_snapshot()
        for client, path, status, code in (
            (self.owner, self.leave, 409, "OWNER_CANNOT_LEAVE"),
            (self.owner, owner_exclude, 409, "OWNER_CANNOT_LEAVE"),
            (self.companion, owner_exclude, 403, "OWNER_REQUIRED"),
            (self.companion, f"{self.members}/{vera_id}/exclude", 403, "OWNER_REQUIRED"),
            (outsider, companion_exclude, 403, "TRIP_ACCESS_DENIED"),
            (outsider, self.leave, 403, "TRIP_ACCESS_DENIED"),
            (self.owner, f"{self.members}/{outsider_id}/exclude", 404, "RESOURCE_NOT_FOUND"),
        ):
            with self.subTest(code=code):
                self.assert_code(post(client, path), status, code)
        self.assertEqual(self.membership_snapshot(), before)
        self.assertEqual(
            Membership.objects.get(trip_id=other_trip["id"], user_id=outsider_id).status, "active",
        )

    def test_private_membership_endpoints_deny_guest_outsider_left_and_excluded(self):
        self.membership(self.companion_id)
        guest = Client(enforce_csrf_checks=True)
        outsider, _ = self.account("gleb", "Глеб")
        left, left_id = self.account("vera", "Вера")
        excluded, excluded_id = self.account("alex", "Александр")
        self.membership(left_id, status="left")
        self.membership(excluded_id, status="excluded")
        before = self.membership_snapshot()
        private_page = f"/trips/{self.trip_id}/members"
        for client, role, status, code in (
            (guest, "guest", 401, "AUTH_REQUIRED"),
            (outsider, "outsider", 403, "TRIP_ACCESS_DENIED"),
            (left, "left", 403, "TRIP_ACCESS_DENIED"),
            (excluded, "excluded", 403, "TRIP_ACCESS_DENIED"),
        ):
            for path in (self.invitation, self.members, self.detail):
                with self.subTest(role=role, get=path):
                    self.assert_code(client.get(path), status, code)
            for path in (self.leave, f"{self.members}/{self.companion_id}/exclude"):
                with self.subTest(role=role, post=path):
                    self.assert_code(post(client, path), status, code)
            with self.subTest(role=role, page=private_page):
                page = client.get(private_page)
                page_status = 302 if role == "guest" else 403
                self.assertNotContains(page, self.trip["title"], status_code=page_status)
                self.assertNotContains(page, self.token, status_code=page_status)
                self.assertIn("no-store", page.headers["Cache-Control"])
                if role == "guest":
                    self.assertRedirects(page, "/?reason=auth", fetch_redirect_response=False)
        self.assertEqual(self.membership_snapshot(), before)

    def test_membership_commands_require_csrf_and_an_empty_body(self):
        self.membership(self.companion_id)
        entrant, _ = self.account("dima", "Дима")
        before = self.membership_snapshot()
        for client, path in (
            (entrant, self.join),
            (self.companion, self.leave),
            (self.owner, f"{self.members}/{self.companion_id}/exclude"),
        ):
            with self.subTest(path=path, token="missing"):
                self.assert_code(client.post(path), 403, "CSRF_FAILED")
            with self.subTest(path=path, token="invalid"):
                real_csrf = client.cookies[settings.CSRF_COOKIE_NAME].value
                wrong_csrf = ("b" if real_csrf[0] == "a" else "a") + real_csrf[1:]
                self.assert_code(
                    client.post(path, HTTP_X_CSRFTOKEN=wrong_csrf), 403, "CSRF_FAILED",
                )
            with self.subTest(path=path, body="unexpected"):
                self.assert_code(post(client, path, {"unexpected": True}), 400, "INVALID_INPUT")
        self.assertEqual(self.membership_snapshot(), before)

    def test_unknown_invitation_is_not_found_in_preview_and_join(self):
        path = "/api/v1/invitations/" + "x" * 43
        self.assert_code(Client().get(path), 404, "INVITATION_NOT_FOUND", "Поездка не найдена")
        self.assert_code(
            post(self.companion, path + "/join"), 404, "INVITATION_NOT_FOUND", "Поездка не найдена",
        )
        self.assertEqual(self.active_count(), 1)


class ConcurrentMembershipTests(MembershipFixtures, TransactionTestCase):
    def test_only_one_of_two_requests_fills_the_last_seat(self):
        second, second_id = self.account("vera", "Вера")
        self.fill_to(29)
        both_ready = Barrier(2, timeout=10)

        def join(client):
            try:
                csrf = client.cookies[settings.CSRF_COOKIE_NAME].value
                both_ready.wait()
                return client.post(
                    self.join, b"", content_type="application/json", HTTP_X_CSRFTOKEN=csrf,
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(join, [self.companion, second]))
        self.assertCountEqual([response.status_code for response in responses], [200, 409])
        for user_id, response in zip((self.companion_id, second_id), responses, strict=True):
            memberships = Membership.objects.filter(trip_id=self.trip_id, user_id=user_id)
            if response.status_code == 200:
                self.assert_joined(response)
                self.assertEqual(memberships.get().status, "active")
            else:
                self.assert_code(response, 409, "TRIP_FULL", "Поездка заполнена")
                self.assertFalse(memberships.exists())
        self.assertEqual(self.active_count(), 30)
