from django.test import Client, TestCase

from tests.accounts.test_api import post
from tests.trips.test_memberships import MembershipFixtures


class InvalidInvitationTests(MembershipFixtures, TestCase):
    def test_invalid_token_is_not_found_on_all_invitation_routes(self):
        for token in ("%00", "x" * 44):
            page = Client().get(f"/invitations/{token}")
            preview = Client().get(f"/api/v1/invitations/{token}")
            join = post(self.companion, f"/api/v1/invitations/{token}/join")
            for route, response in (("page", page), ("preview", preview), ("join", join)):
                with self.subTest(route=route, token=token):
                    self.assertEqual(response.status_code, 404)
                    self.assertIn("no-store", response.headers["Cache-Control"])
                    if route == "page":
                        self.assertContains(response, "Поездка не найдена", status_code=404)
                    else:
                        self.assert_code(response, 404, "INVITATION_NOT_FOUND")
        self.assertEqual(self.active_count(), 1)
