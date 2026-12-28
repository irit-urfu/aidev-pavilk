from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from apps.voting.models import Vote
from tests.trips.test_completion import CompletionFixtures


class IndependentVoteAcceptance(CompletionFixtures, TransactionTestCase):
    def test_second_member_can_vote_while_first_member_write_is_in_progress(self):
        place = self.place("Музей", 500)
        poll = self.poll(place)
        first_inside_write = Event()
        release_first = Event()
        original = Vote.objects.update_or_create

        def wait_on_first_member(*args, **kwargs):
            if str(kwargs.get("user_id")) == str(self.owner_id):
                first_inside_write.set()
                if not release_first.wait(timeout=8):
                    raise RuntimeError("Timed out waiting for concurrent vote")
            return original(*args, **kwargs)

        def submit(client, choice):
            try:
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout TO '1200ms'")
                    response = self.vote(poll, place, choice, client)
                    return response.status_code, response.json()
            finally:
                connections.close_all()

        with patch.object(Vote.objects, "update_or_create", side_effect=wait_on_first_member):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(submit, self.owner, "for")
                try:
                    self.assertTrue(first_inside_write.wait(timeout=5))
                    second_status, second = pool.submit(submit, self.companion, "against").result(timeout=5)
                finally:
                    release_first.set()
                first_status, first_write = first.result(timeout=5)

        self.assertEqual(second_status, 200, second)
        self.assertEqual(first_status, 200, first_write)
        self.assertEqual(second["choice"], "against")
        self.assertEqual(first_write["choice"], "for")
        self.assertEqual(first_write["totals"], {"for_count": 1, "against_count": 1})
