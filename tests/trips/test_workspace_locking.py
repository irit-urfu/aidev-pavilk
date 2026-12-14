from concurrent.futures import ThreadPoolExecutor

from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from apps.trips.models import Trip
from tests.trips.test_completion import CompletionFixtures


class WorkspaceLockAcceptance(CompletionFixtures, TransactionTestCase):
    def test_places_read_can_run_during_non_key_trip_lock(self):
        self.place("Музей", 500)

        def read_while_vote_holds_lock():
            try:
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout TO '1200ms'")
                    response = self.companion.get(self.places)
                    result = response.json()
                    return response.status_code, result
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool, transaction.atomic():
            Trip.objects.select_for_update(no_key=True).get(pk=self.trip_id)
            status, payload = pool.submit(read_while_vote_holds_lock).result(timeout=10)
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["places"][0]["title"], "Музей")
        self.assertEqual(payload["cost"]["per_group"], 1000)
