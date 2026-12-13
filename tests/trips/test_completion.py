import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.conf import settings
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase

from tests.accounts.test_api import LOGIN, PASSWORD, TRIPS, post
from tests.trips.test_memberships import MembershipFixtures


class CompletionFixtures(MembershipFixtures):
    def setUp(self):
        super().setUp()
        self.membership(self.companion_id)
        self.places = self.detail + "/places"
        self.cost = self.detail + "/cost"
        self.polls = self.detail + "/polls"
        self.fixation = self.detail + "/fixation"

    def read(self, path, client=None):
        response = (client or self.owner).get(path)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def send(self, client, method, path, fields=None):
        data = b"" if fields is None else json.dumps(fields)
        return client.generic(
            method, path, data, content_type="application/json",
            HTTP_X_CSRFTOKEN=client.cookies[settings.CSRF_COOKIE_NAME].value,
        )

    def place(self, title, price=None, client=None, path=None):
        response = post(client or self.owner, path or self.places, {"title": title, "price": price})
        self.assertEqual(response.status_code, 201)
        return response.json()["place"]

    def poll(self, *places):
        response = post(self.owner, self.polls, {"place_ids": [place["id"] for place in places]})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def vote(self, poll, place, choice, client=None):
        return self.send(
            client or self.companion, "PUT",
            f"{self.polls}/{poll['id']}/places/{place['id']}/my-vote", {"choice": choice},
        )

    def assert_ok(self, response, status=200):
        self.assertEqual(response.status_code, status)
        return response.json() if status != 204 else None


class PlacesAcceptance(CompletionFixtures, TestCase):
    def test_add_list_change_delete_and_recalculate(self):
        first = self.place("  Кремль  ", 500)
        second = self.place("Музей ИЗО", 1000, self.companion)
        third = self.place("Кафе", None)
        self.place("Бесплатный вход", 0)
        state = self.read(self.places)
        self.assertEqual([p["title"] for p in state["places"]], [
            "Кремль", "Музей ИЗО", "Кафе", "Бесплатный вход",
        ])
        self.assertEqual(second["author_id"], self.companion_id)
        self.assertEqual(second["author_name"], "Борис")
        self.assertEqual(state["cost"]["per_person"], 1500)
        self.assertEqual(state["cost"]["per_group"], 3000)
        self.assertEqual(state["cost"]["unpriced_count"], 1)
        record = self.read(f"{self.places}/{first['id']}", self.companion)
        self.assertFalse(record["can_edit"])
        path = f"{self.places}/{second['id']}"
        patched = self.assert_ok(self.send(self.companion, "PATCH", path, {"price": 800, "description": "Выставка"}))
        self.assertEqual(patched["cost"]["per_group"], 2600)
        self.assertEqual(self.read(path)["description"], "Выставка")
        cost = self.assert_ok(self.send(self.owner, "PATCH", self.detail, {"currency": "EUR"}))["cost"]
        self.assertEqual((cost["currency"], cost["per_person"]), ("EUR", 1300))
        self.assert_ok(self.send(self.owner, "DELETE", f"{self.places}/{third['id']}"))
        self.assertEqual(self.read(self.cost)["unpriced_count"], 0)

    def test_validation_and_hundredth_place(self):
        for fields, field in (
            ({"title": " "}, "title"), ({"title": "Я" * 101}, "title"),
            ({"title": "Кремль", "description": "Я" * 2001}, "description"),
            *(({"title": "Кремль", "price": value}, "price") for value in (-1, 12.5, True, 10000001)),
        ):
            with self.subTest(field=field, price=fields.get("price")):
                response = post(self.owner, self.places, fields)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "INVALID_INPUT")
                self.assertIn(field, response.json()["error"]["fields"])
        self.assertEqual(self.read(self.places)["places"], [])
        self.place("Я" * 100, 10000000)
        from apps.places.models import Place
        Place.objects.bulk_create([
            Place(trip_id=self.trip_id, author_id=self.owner_id, title=f"Место {index}")
            for index in range(98)
        ])
        self.place("Сотое место")
        self.assert_code(post(self.owner, self.places, {"title": "Лишнее"}), 409, "PLACE_LIMIT")
        self.assertEqual(len(self.read(self.places)["places"]), 100)

    def test_author_keeps_place_after_leaving_and_can_edit_again_after_join(self):
        place = self.place("Музей ИЗО", 1000, self.companion)
        path = f"{self.places}/{place['id']}"
        self.assert_code(self.send(self.companion, "PATCH", self.places + "/" + self.place("Кремль")["id"],
                                   {"price": 1}), 403, "PLACE_EDIT_FORBIDDEN")
        self.assert_ok(post(self.companion, self.leave), 204)
        self.assert_code(self.companion.get(path), 403, "TRIP_ACCESS_DENIED")
        self.assertEqual(self.read(path)["author_name"], "Борис")
        self.assertTrue(self.read(path)["can_edit"])
        self.assertEqual(self.read(self.cost)["participant_count"], 1)
        self.assert_joined(post(self.companion, self.join))
        self.assertTrue(self.read(path, self.companion)["can_edit"])
        self.assert_ok(self.send(self.companion, "DELETE", path))
        self.assert_code(self.owner.get(path), 404, "RESOURCE_NOT_FOUND")

    def test_resource_from_another_trip_and_unauthorized_write_are_rejected(self):
        other = self.create_trip(self.owner, "Сочи")
        beach = self.place("Пляж", path=f"{TRIPS}/{other['id']}/places")
        self.assert_code(self.owner.get(f"{self.places}/{beach['id']}"), 404, "RESOURCE_NOT_FOUND")
        outsider, _ = self.account("gleb", "Глеб")
        self.assert_code(post(outsider, self.places, {"title": "Кафе"}), 403, "TRIP_ACCESS_DENIED")
        self.assertEqual(self.read(self.places)["places"], [])


class VotingAcceptance(CompletionFixtures, TestCase):
    def test_vote_change_cancel_late_member_results_and_close(self):
        place = self.place("Кремль")
        other = self.place("Кафе")
        poll = self.poll(place)
        self.assertEqual([entry["place_id"] for entry in poll["places"]], [place["id"]])
        late, late_id = self.account("dima", "Дима")
        self.assert_joined(post(late, self.join))
        self.assertTrue(self.read(self.polls + "/latest", late)["poll"]["can_vote"])
        self.assert_ok(self.vote(poll, place, "for", late))
        voted = self.assert_ok(self.vote(poll, place, "for"))
        self.assertEqual(voted["totals"], {"for_count": 2, "against_count": 0})
        self.assertEqual(voted["choice"], "for")
        self.assertEqual(voted["cost"]["participant_count"], 3)
        self.assertEqual(self.assert_ok(self.vote(poll, place, "against"))["totals"],
                         {"for_count": 1, "against_count": 1})
        self.assertEqual(self.assert_ok(self.vote(poll, place, None))["totals"],
                         {"for_count": 1, "against_count": 0})
        self.assert_code(self.vote(poll, other, "for"), 404, "RESOURCE_NOT_FOUND")
        results_path = f"{self.polls}/{poll['id']}/results"
        self.assertEqual(self.read(results_path)["voters_by_place"][place["id"]],
                         [{"user_id": late_id, "name": "Дима", "choice": "for"}])
        close = f"{self.polls}/{poll['id']}/close"
        self.assert_code(post(self.companion, close), 403, "OWNER_REQUIRED")
        first_close = self.assert_ok(post(self.owner, close))
        self.assertEqual(first_close["poll"]["status"], "closed")
        self.assertEqual(self.assert_ok(post(self.owner, close)), first_close)
        self.assert_code(self.vote(poll, place, "against"), 409, "POLL_CLOSED")
        self.assertNotEqual(self.poll(place)["id"], poll["id"])

    def test_start_rejects_empty_duplicate_foreign_and_second_active_poll(self):
        place = self.place("Кремль")
        foreign_trip = self.create_trip(self.owner, "Сочи")
        foreign = self.place("Пляж", path=f"{TRIPS}/{foreign_trip['id']}/places")
        for ids, code in (([], "NO_PLACES_SELECTED"), ([place["id"]] * 2, "INVALID_PLACE_IDS"),
                          ([foreign["id"]], "INVALID_PLACE_IDS"),
                          ([str(uuid4())], "INVALID_PLACE_IDS")):
            self.assert_code(post(self.owner, self.polls, {"place_ids": ids}), 400, code)
        self.assert_code(post(self.companion, self.polls, {"place_ids": [place["id"]]}), 403, "OWNER_REQUIRED")
        self.poll(place)
        self.assert_code(post(self.owner, self.polls, {"place_ids": [place["id"]]}), 409, "POLL_ACTIVE")

    def test_delete_place_and_trip_cascades_and_keeps_accounts(self):
        place = self.place("Кремль")
        remaining = self.place("Кафе")
        poll = self.poll(place)
        self.assert_ok(self.vote(poll, place, "for"))
        self.assert_ok(self.send(self.owner, "DELETE", f"{self.places}/{place['id']}"))
        result = self.read(f"{self.polls}/{poll['id']}/results")
        self.assertEqual(result["poll"]["places"], [])
        self.assertEqual(result["poll"]["status"], "active")
        self.assertEqual(result["voters_by_place"], {})
        self.assert_ok(post(self.owner, f"{self.polls}/{poll['id']}/close"))
        next_poll = self.poll(remaining)
        self.assert_ok(self.vote(next_poll, remaining, "against"))
        self.assert_code(self.send(self.companion, "DELETE", self.detail), 403, "OWNER_REQUIRED")
        self.assert_ok(self.send(self.owner, "DELETE", self.detail), 204)
        self.assertEqual(self.read(TRIPS), {"trips": []})
        self.assertEqual(self.read(TRIPS, self.companion), {"trips": []})
        self.assert_code(Client().get(self.preview), 404, "INVITATION_NOT_FOUND")
        from apps.accounts.models import Account
        from apps.places.models import Place
        from apps.trips.models import Membership
        from apps.voting.models import Poll, PollPlace, Vote

        for model in (Place, Membership, Poll, PollPlace):
            self.assertFalse(model.objects.filter(trip_id=self.trip_id).exists())
        self.assertFalse(Vote.objects.filter(poll_id__in=[poll["id"], next_poll["id"]]).exists())
        self.assertEqual(Account.objects.filter(pk__in=[self.owner_id, self.companion_id]).count(), 2)


class ConcurrentVoteAcceptance(CompletionFixtures, TransactionTestCase):
    def test_ten_identical_requests_leave_one_vote(self):
        place = self.place("Кремль")
        poll = self.poll(place)
        clients = [self.companion]
        for _ in range(9):
            client = Client(enforce_csrf_checks=True)
            self.assertEqual(post(client, LOGIN, {"email": "boris@example.test", "password": PASSWORD}).status_code, 200)
            clients.append(client)
        ready = Barrier(10, timeout=15)

        def submit(client):
            try:
                ready.wait()
                return self.vote(poll, place, "for", client)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=10) as pool:
            responses = list(pool.map(submit, clients))
        for response in responses:
            self.assertEqual(self.assert_ok(response)["totals"], {"for_count": 1, "against_count": 0})
        self.assertEqual(len(self.read(f"{self.polls}/{poll['id']}/results")["voters_by_place"][place["id"]]), 1)
        from apps.voting.models import Vote
        vote = Vote.objects.get(poll_id=poll["id"], place_id=place["id"], user_id=self.companion_id)
        self.assertEqual(vote.choice, "for")
        self.assertEqual(Vote.objects.filter(poll_id=poll["id"]).count(), 1)


class FixationAcceptance(CompletionFixtures, TestCase):
    def test_fixation_uses_last_poll_and_only_selected_cost(self):
        first = self.place("Кремль", 500)
        second = self.place("Музей ИЗО", 1000)
        third = self.place("Кафе")
        poll = self.poll(first, second)
        self.assert_ok(self.vote(poll, first, "for"))
        self.assert_ok(self.vote(poll, second, "against"))
        initial = self.read(self.fixation)
        self.assertEqual(initial["suggested_ids"], [first["id"]])
        self.assertEqual(initial["places"][2]["vote_totals"], None)
        self.assert_code(self.send(self.owner, "PUT", self.fixation, {"place_ids": []}), 400, "NO_PLACES_SELECTED")
        self.assert_code(self.send(self.owner, "PUT", self.fixation, {"place_ids": [str(uuid4())]}),
                         400, "INVALID_PLACE_IDS")
        self.assert_code(self.send(self.companion, "PUT", self.fixation, {"place_ids": [first["id"]]}),
                         403, "OWNER_REQUIRED")
        self.assert_code(self.companion.get(self.fixation), 403, "OWNER_REQUIRED")
        self.assert_code(self.send(self.companion, "DELETE", self.fixation), 403, "OWNER_REQUIRED")
        fixed = self.assert_ok(self.send(self.owner, "PUT", self.fixation, {"place_ids": [first["id"], third["id"]]}))
        self.assertTrue(fixed["is_fixed"])
        self.assertEqual((fixed["cost"]["per_person"], fixed["cost"]["per_group"],
                          fixed["cost"]["unpriced_count"]), (500, 1000, 1))
        self.assertTrue(self.read(self.detail)["is_fixed"])
        self.assertEqual([p["in_fixed_list"] for p in self.read(self.places)["places"]], [True, False, True])
        self.assert_code(self.send(self.owner, "PUT", self.fixation, {"place_ids": [second["id"]]}), 409, "ALREADY_FIXED")
        self.assert_code(post(self.owner, self.polls, {"place_ids": [first["id"]]}),
                         409, "FIXED_CANNOT_START")
        self.assert_code(self.vote(poll, first, None), 409, "FIXED_CANNOT_VOTE")
        self.assert_ok(post(self.companion, self.leave), 204)
        self.assertEqual(self.read(self.cost)["per_group"], 500)
        self.assertEqual(self.read(f"{self.polls}/{poll['id']}/results")["poll"]["places"][0]["for_count"], 1)
        self.assert_joined(post(self.companion, self.join))
        self.assertFalse(self.assert_ok(self.send(self.owner, "DELETE", self.fixation))["is_fixed"])
        self.assert_ok(self.vote(poll, first, None))
        self.assertEqual(self.read(self.cost)["per_person"], 1500)

    def test_unfixed_exit_clears_votes_in_active_and_closed_polls(self):
        place = self.place("Кремль", 500)
        closed = self.poll(place)
        self.assert_ok(self.vote(closed, place, "for"))
        self.assert_ok(post(self.owner, f"{self.polls}/{closed['id']}/close"))
        active = self.poll(place)
        self.assert_ok(self.vote(active, place, "against"))
        self.assert_ok(post(self.companion, self.leave), 204)
        for poll in (closed, active):
            self.assertEqual(self.read(f"{self.polls}/{poll['id']}/results")["voters_by_place"][place["id"]], [])
        self.assert_joined(post(self.companion, self.join))
        self.assertEqual(self.read(self.polls + "/latest", self.companion)["poll"]["places"][0]["my_choice"], None)

    def test_deleting_last_fixed_place_restores_all_remaining_cost(self):
        first = self.place("Кремль", 500)
        second = self.place("Музей ИЗО", 1000)
        third = self.place("Кафе")
        self.assert_ok(self.send(self.owner, "PUT", self.fixation, {"place_ids": [first["id"], third["id"]]}))
        first_removal = self.assert_ok(self.send(self.owner, "DELETE", f"{self.places}/{first['id']}"))
        self.assertTrue(first_removal["is_fixed"])
        last_removal = self.assert_ok(self.send(self.owner, "DELETE", f"{self.places}/{third['id']}"))
        self.assertFalse(last_removal["is_fixed"])
        self.assertEqual(last_removal["cost"]["per_group"], 2000)
        self.assertEqual([p["id"] for p in last_removal["cost"]["places"]], [second["id"]])


class CompletionAccessAcceptance(CompletionFixtures, TestCase):
    def test_closed_routes_reject_each_inactive_or_unrelated_viewer_without_changes(self):
        place = self.place("Кремль", 500)
        poll = self.poll(place)
        _, target_id = self.account("alex", "Александр")
        self.membership(target_id)
        from apps.places.models import Place
        from apps.planning.models import FixedPlace
        from apps.trips.models import Membership, Trip
        from apps.voting.models import Poll, PollPlace, Vote

        guest = Client(enforce_csrf_checks=True)
        guest.get("/")
        outsider, _ = self.account("gleb", "Глеб")
        left, left_id = self.account("vera", "Вера")
        excluded, excluded_id = self.account("egor", "Егор")
        self.membership(left_id, "left")
        self.membership(excluded_id, "excluded")
        models = (Trip, Membership, Place, FixedPlace, Poll, PollPlace, Vote)

        def snapshot():
            return [list(model.objects.order_by("pk").values()) for model in models]

        before = snapshot()
        place_path = f"{self.places}/{place['id']}"
        poll_path = f"{self.polls}/{poll['id']}"
        for client, code, status in (
            (guest, "AUTH_REQUIRED", 401), (outsider, "TRIP_ACCESS_DENIED", 403),
            (left, "TRIP_ACCESS_DENIED", 403), (excluded, "TRIP_ACCESS_DENIED", 403),
        ):
            for path in (self.detail, self.places, place_path, self.cost, self.polls + "/latest",
                         poll_path + "/results", self.fixation):
                with self.subTest(code=code, get=path):
                    self.assert_code(client.get(path), status, code)
            for method, path, fields in (
                ("PATCH", self.detail, {"title": "Пермь"}), ("DELETE", self.detail, None),
                ("POST", self.places, {"title": "Музей ИЗО"}),
                ("PATCH", place_path, {"price": 1}), ("DELETE", place_path, None),
                ("POST", self.polls, {"place_ids": [place["id"]]}),
                ("PUT", f"{poll_path}/places/{place['id']}/my-vote", {"choice": "for"}),
                ("POST", poll_path + "/close", None),
                ("PUT", self.fixation, {"place_ids": [place["id"]]}), ("DELETE", self.fixation, None),
            ):
                with self.subTest(code=code, method=method, path=path):
                    self.assert_code(self.send(client, method, path, fields), status, code)
        self.assertEqual(snapshot(), before)
