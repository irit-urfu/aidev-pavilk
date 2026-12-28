import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.sessions.models import Session
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from apps.accounts.models import Account, LoginAttempts


REGISTER = "/api/v1/account/register"
LOGIN = "/api/v1/account/login"
LOGOUT = "/api/v1/account/logout"
TRIPS = "/api/v1/trips"
PASSWORD = "abcd1234"
EMAIL = "d@example.test"


def post(client, path, data=None):
    client.get("/")
    token = client.cookies[settings.CSRF_COOKIE_NAME].value
    body = b"" if data is None else json.dumps(data)
    return client.post(path, body, content_type="application/json", HTTP_X_CSRFTOKEN=token)


def register(client, **fields):
    values = {"email": EMAIL, "password": PASSWORD, "name": "Дима"}
    return post(client, REGISTER, values | fields)


class AccountApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.existing = Account.objects.create(
            email="a@example.test",
            name="Анна",
            password_hash=make_password(PASSWORD),
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.start = timezone.now()

    def assert_error(self, response, status, code, message, fields=None):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        expected = {"code": code, "message": message}
        if fields is not None:
            expected["fields"] = fields
        self.assertEqual(response.json(), {"error": expected})

    def post_at(self, offset, path, data=None):
        with patch("apps.accounts.clock.now", return_value=self.start + offset):
            return post(self.client, path, data)

    def trips_at(self, offset):
        with patch("apps.accounts.clock.now", return_value=self.start + offset):
            return self.client.get(TRIPS)

    def test_register_creates_account_and_opens_empty_list(self):
        anonymous_session = self.client.session
        anonymous_key = anonymous_session.session_key
        response = register(self.client, email="D@Example.TEST", name="  Дима  ")

        self.assertEqual(response.status_code, 201)
        account = Account.objects.get(email=EMAIL)
        self.assertEqual(UUID(response.json()["id"]), account.id)
        self.assertEqual(response.json(), {"id": str(account.id), "name": "Дима"})
        self.assertTrue(account.password_hash.startswith("argon2$argon2id$"))
        self.assertTrue(check_password(PASSWORD, account.password_hash))
        self.assertNotIn(PASSWORD, repr(list(Account.objects.filter(pk=account.pk).values())))
        cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertNotEqual(cookie.value, anonymous_key)
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        session = Session.objects.get(session_key=cookie.value)
        self.assertNotIn(PASSWORD, repr(session.get_decoded()))
        self.assertIn("no-store", response.headers["Cache-Control"])
        result = self.client.get(TRIPS)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"trips": []})
        self.assertIn("no-store", result.headers["Cache-Control"])

    def test_duplicate_email_is_rejected_case_insensitively(self):
        for email in (self.existing.email, self.existing.email.upper()):
            with self.subTest(email=email):
                self.assert_error(
                    register(self.client, email=email),
                    409,
                    "EMAIL_TAKEN",
                    "Почта уже зарегистрирована",
                )
        self.assertEqual(Account.objects.count(), 1)
        self.assertEqual(self.client.get(TRIPS).status_code, 401)

    def test_registration_rejects_invalid_fields_without_creating_account(self):
        cases = [
            ("email", "dexample.test", "Некорректная почта"),
            ("email", "x@localhost", "Некорректная почта"),
            ("name", "", "Укажите имя"),
            ("name", "   ", "Укажите имя"),
            ("password", "x" * 7, "Пароль должен быть не короче 8 символов"),
            ("password", "x" * 73, "Слишком длинное значение"),
            ("name", "я" * 51, "Слишком длинное значение"),
        ]
        for field, value, message in cases:
            with self.subTest(field=field, value=value):
                self.assert_error(
                    register(self.client, **{field: value}),
                    400,
                    "INVALID_INPUT",
                    "Проверьте поля",
                    {field: message},
                )
        self.assertEqual(Account.objects.count(), 1)

    def test_registration_accepts_upper_length_boundaries(self):
        name = "я" * 50
        password = "ю" * 72
        response = register(self.client, name=f" {name} ", password=password)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["name"], name)
        self.assertTrue(check_password(password, Account.objects.get(email=EMAIL).password_hash))

    def test_login_rotates_key_and_ignores_email_case(self):
        anonymous_key = self.client.session.session_key
        response = post(self.client, LOGIN, {
            "email": self.existing.email.upper(), "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"id": str(self.existing.id), "name": "Анна"})
        self.assertNotEqual(response.cookies[settings.SESSION_COOKIE_NAME].value, anonymous_key)
        self.assertEqual(self.client.get(TRIPS).json(), {"trips": []})

    def test_wrong_password_and_unknown_email_have_same_error(self):
        for email in (self.existing.email, "x@example.test"):
            with self.subTest(email=email):
                self.assert_error(
                    post(self.client, LOGIN, {"email": email, "password": "wrongpass"}),
                    401,
                    "BAD_CREDENTIALS",
                    "Неверная почта или пароль",
                )
        self.assertEqual(self.client.get(TRIPS).status_code, 401)

    def test_logout_revokes_old_key_and_can_be_repeated(self):
        self.assertEqual(register(self.client).status_code, 201)
        key = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        response = post(self.client, LOGOUT)
        self.assertEqual((response.status_code, response.content), (204, b""))
        self.assertFalse(Session.objects.filter(session_key=key).exists())
        other_client = Client()
        other_client.cookies[settings.SESSION_COOKIE_NAME] = key
        stale = other_client.get(TRIPS)
        self.assert_error(stale, 401, "AUTH_REQUIRED", "Войдите снова")
        self.assertIn("no-store", stale.headers["Cache-Control"])
        self.assertEqual(post(self.client, LOGOUT).status_code, 204)

    def test_logout_rejects_a_body_without_revoking_the_session(self):
        self.assertEqual(register(self.client).status_code, 201)

        response = post(self.client, LOGOUT, {"unexpected": True})

        self.assert_error(response, 400, "INVALID_INPUT", "Проверьте поля")
        self.assertEqual(self.client.get(TRIPS).status_code, 200)

    def test_missing_session_cannot_read_trips(self):
        self.assert_error(self.client.get(TRIPS), 401, "AUTH_REQUIRED", "Войдите снова")

    def test_session_expires_at_30_days_and_refreshes_on_successful_reads(self):
        for offsets, expected in (
            ([timedelta(days=30) - timedelta(minutes=1)], [200]),
            ([timedelta(days=30)], [401]),
            ([timedelta(days=20), timedelta(days=40)], [200, 200]),
        ):
            with self.subTest(offsets=offsets):
                self.client = Client(enforce_csrf_checks=True)
                response = self.post_at(timedelta(), LOGIN, {
                    "email": self.existing.email, "password": PASSWORD,
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual([self.trips_at(offset).status_code for offset in offsets], expected)

    def test_public_page_does_not_extend_session(self):
        response = self.post_at(timedelta(), LOGIN, {
            "email": self.existing.email, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        with patch("apps.accounts.clock.now", return_value=self.start + timedelta(days=20)):
            self.assertEqual(self.client.get("/").status_code, 200)
        expired = self.trips_at(timedelta(days=30))
        self.assert_error(expired, 401, "AUTH_REQUIRED", "Войдите снова")

    def test_four_failures_allow_login_and_success_clears_history(self):
        for index in range(4):
            response = self.post_at(timedelta(minutes=index), LOGIN, {
                "email": self.existing.email, "password": "wrongpass",
            })
            self.assertEqual(response.status_code, 401)
        self.assertEqual(self.post_at(timedelta(minutes=4), LOGIN, {
            "email": self.existing.email, "password": PASSWORD,
        }).status_code, 200)
        attempts = LoginAttempts.objects.filter(pk=self.existing.email).first()
        if attempts is not None:
            self.assertEqual(attempts.failure_times, [])
            self.assertIsNone(attempts.blocked_until)

    def test_five_failures_block_email_until_minute_15(self):
        for index in range(5):
            email = self.existing.email.upper() if index % 2 else self.existing.email
            response = self.post_at(timedelta(minutes=index), LOGIN, {
                "email": email, "password": "wrongpass",
            })
            self.assertEqual(response.status_code, 401)
        blocked = self.post_at(timedelta(minutes=18, seconds=59), LOGIN, {
            "email": self.existing.email, "password": PASSWORD,
        })
        self.assert_error(
            blocked, 429, "LOGIN_LIMIT",
            "Слишком много попыток входа. Попробуйте через 15 минут",
        )
        other = Account.objects.create(
            email="other@example.test", name="Ольга", password_hash=self.existing.password_hash,
        )
        self.assertEqual(self.post_at(timedelta(minutes=6), LOGIN, {
            "email": other.email, "password": PASSWORD,
        }).status_code, 200)
        self.assertEqual(self.post_at(timedelta(minutes=19), LOGIN, {
            "email": self.existing.email, "password": PASSWORD,
        }).status_code, 200)

    def test_five_failures_across_16_minutes_do_not_block(self):
        for index in range(5):
            response = self.post_at(timedelta(minutes=4 * index), LOGIN, {
                "email": self.existing.email, "password": "wrongpass",
            })
            self.assertEqual(response.status_code, 401)
        self.assertEqual(self.post_at(timedelta(minutes=17), LOGIN, {
            "email": self.existing.email, "password": PASSWORD,
        }).status_code, 200)

    def test_writes_without_valid_csrf_are_rejected(self):
        for path, body in (
            (REGISTER, {"email": EMAIL, "password": PASSWORD, "name": "Дима"}),
            (LOGIN, {"email": self.existing.email, "password": PASSWORD}),
            (LOGOUT, {}),
        ):
            for headers in ({}, {"HTTP_X_CSRFTOKEN": "x" * 32}):
                with self.subTest(path=path, headers=headers):
                    self.client.get("/")
                    response = self.client.post(
                        path, json.dumps(body), content_type="application/json", **headers,
                    )
                    self.assert_error(
                        response, 403, "CSRF_FAILED", "Обновите страницу и повторите действие",
                    )
        self.assertEqual(Account.objects.count(), 1)
        self.assertEqual(Session.objects.count(), 0)
        self.assertEqual(LoginAttempts.objects.count(), 0)

    def test_malformed_registration_payload_is_rejected(self):
        self.client.get("/")
        token = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        response = self.client.post(
            REGISTER, "{bad json", content_type="application/json", HTTP_X_CSRFTOKEN=token,
        )
        self.assert_error(response, 400, "INVALID_INPUT", "Проверьте поля")
        self.assertEqual(Account.objects.count(), 1)


class ConcurrentAccountApiTests(TransactionTestCase):
    def run_concurrently(self, operation, values):
        barrier = Barrier(len(values))

        def request(value):
            client = Client(enforce_csrf_checks=True)
            try:
                barrier.wait(timeout=10)
                return operation(client, value)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(values)) as executor:
            return list(executor.map(request, values))

    def test_concurrent_registration_creates_one_account(self):
        def attempt(client, email):
            return register(client, email=email)

        responses = self.run_concurrently(attempt, [EMAIL, EMAIL.upper()])
        self.assertEqual(
            Counter(response.status_code for response in responses), {201: 1, 409: 1},
        )
        conflict = next(response for response in responses if response.status_code == 409)
        self.assertEqual(conflict.json()["error"]["code"], "EMAIL_TAKEN")
        self.assertEqual(list(Account.objects.values_list("email", flat=True)), [EMAIL])

    def test_concurrent_failures_complete_the_threshold(self):
        account = Account.objects.create(
            email=EMAIL, name="Дима", password_hash=make_password(PASSWORD),
        )
        client = Client(enforce_csrf_checks=True)
        for _ in range(3):
            response = post(client, LOGIN, {"email": account.email, "password": "wrongpass"})
            self.assertEqual(response.status_code, 401)

        def attempt(worker_client, email):
            return post(worker_client, LOGIN, {"email": email, "password": "wrongpass"})

        responses = self.run_concurrently(attempt, [EMAIL, EMAIL.upper()])
        self.assertEqual([response.status_code for response in responses], [401, 401])
        response = post(client, LOGIN, {"email": EMAIL, "password": PASSWORD})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error"]["code"], "LOGIN_LIMIT")

    def test_concurrent_first_failures_share_one_counter(self):
        def attempt(client, email):
            return post(client, LOGIN, {"email": email, "password": "wrongpass"})

        responses = self.run_concurrently(attempt, [EMAIL, EMAIL.upper()])
        self.assertEqual([response.status_code for response in responses], [401, 401])
        self.assertEqual(LoginAttempts.objects.count(), 1)
        self.assertEqual(len(LoginAttempts.objects.get(email=EMAIL).failure_times), 2)
