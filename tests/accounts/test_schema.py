from uuid import UUID

from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import Account, LoginAttempts


class AccountSchemaTests(TestCase):
    def test_account_id_is_uuid_and_normalized_email_is_unique(self):
        fields = {
            "email": "schema@example.test",
            "name": "Дима",
            "password_hash": "fixture-hash",
        }
        account = Account.objects.create(**fields)
        self.assertIsInstance(account.id, UUID)
        self.assertEqual(Account.objects.get(pk=account.id).email, fields["email"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            Account.objects.create(**fields)

    def test_session_can_be_saved_and_read_by_key(self):
        session = SessionStore()
        session["account_id"] = str(UUID(int=1))
        session.save()

        stored = Session.objects.get(session_key=session.session_key)
        self.assertEqual(stored.get_decoded(), {"account_id": str(UUID(int=1))})

    def test_attempt_counter_is_keyed_by_normalized_email(self):
        LoginAttempts.objects.create(email="schema@example.test")
        counter = LoginAttempts.objects.get(pk="schema@example.test")
        self.assertEqual(counter.failure_times, [])
        self.assertIsNone(counter.blocked_until)
