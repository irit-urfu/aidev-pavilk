import logging
from secrets import token_urlsafe

from django.test import SimpleTestCase


class InvitationLoggingTests(SimpleTestCase):
    def record_line(self, address):
        logger = logging.getLogger("django.server")
        record = logging.LogRecord(
            logger.name, logging.INFO, __file__, 1,
            '"%s" %s', (f"GET {address} HTTP/1.1", "200"), None,
        )
        self.assertTrue(logger.filter(record))
        return record.getMessage()

    def test_hides_token_in_invitation_path_and_account_query(self):
        token = token_urlsafe(32)
        for prefix in ("/invitations/", "/api/v1/invitations/", "/?mode=register&invite="):
            with self.subTest(prefix=prefix):
                output = self.record_line(prefix + token)
                self.assertIn("[redacted]", output)
                self.assertTrue(token not in output, "Invitation token is present in the Django log")

    def test_hides_token_in_encoded_path_and_account_parameter(self):
        token = token_urlsafe(32)
        for prefix in ("/%69nvitations/", "/api/v1/invit%61tions/", "/?%69nvite="):
            with self.subTest(prefix=prefix):
                output = self.record_line(prefix + token + "?extra=%0a%E2%80%A8%E2%80%A9")
                self.assertTrue(token not in output, "Invitation token is present in the Django log")
                self.assertNotIn("\n", output)
                self.assertEqual(len(output.splitlines()), 1)
                self.assertIn("[redacted]", output)
