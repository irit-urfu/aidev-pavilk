from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.test import Client, TestCase
from django.utils import timezone

from .test_api import LOGOUT, post, register


class AccountPageTests(TestCase):
    def test_registration_form_has_browser_limits_and_csrf(self):
        response = self.client.get("/?mode=register")

        self.assertContains(response, "Зарегистрироваться")
        self.assertContains(response, 'data-character-limit="72"')
        self.assertContains(response, 'data-character-limit="50"')
        self.assertIn(settings.CSRF_COOKIE_NAME, response.cookies)

    def test_guest_is_redirected_and_sign_in_message_is_shown(self):
        response = self.client.get("/trips")
        self.assertRedirects(response, "/?reason=auth")
        self.assertContains(self.client.get(response.url), "Войдите снова")
        self.assertNotContains(self.client.get("/"), "Войдите снова")

    def test_signup_opens_trips_and_logout_blocks_the_saved_url(self):
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(register(browser, name="Дима").status_code, 201)
        trips = browser.get("/trips")
        self.assertContains(trips, "Мои поездки")
        self.assertContains(trips, "Дима")
        self.assertContains(trips, "У вас пока нет поездок")
        self.assertIn("no-store", trips.headers["Cache-Control"])
        self.assertEqual(post(browser, LOGOUT).status_code, 204)
        self.assertRedirects(browser.get("/trips"), "/?reason=auth")

    def test_closed_html_page_expires_at_exact_idle_boundary(self):
        now = timezone.now()
        with patch("apps.accounts.clock.now", return_value=now):
            self.assertEqual(register(self.client).status_code, 201)
        with patch("apps.accounts.clock.now", return_value=now + timedelta(days=30)):
            self.assertRedirects(self.client.get("/trips"), "/?reason=auth")
