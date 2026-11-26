from dataclasses import replace
from unittest import TestCase
from uuid import UUID

from apps.planning.cost import calculate_cost, Cost, PlaceForCost


class CalculateCostTests(TestCase):
    def setUp(self):
        self.kremlin = PlaceForCost(UUID(int=1), "Кремль", 500)
        self.museum = PlaceForCost(UUID(int=2), "Музей ИЗО", 1000)
        self.cafe = PlaceForCost(UUID(int=3), "Кафе", None)
        self.places = (self.kremlin, self.museum, self.cafe)
        self.fixed_ids = frozenset({self.kremlin.id, self.cafe.id})

    def test_fixed_list_includes_only_selected_places(self):
        result = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=self.fixed_ids, active_count=3
        )

        self.assertEqual(
            result, Cost("RUB", "fixed", 500, 1500, 3, 1, (self.kremlin, self.cafe))
        )

    def test_without_fixation_includes_all_places(self):
        result = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=frozenset(), active_count=3
        )

        self.assertEqual(result, Cost("RUB", "all", 1500, 4500, 3, 1, self.places))

    def test_empty_trip_keeps_currency_and_counts_owner(self):
        result = calculate_cost(
            currency="EUR", places=(), fixed_ids=frozenset(), active_count=1
        )

        self.assertEqual(result, Cost("EUR", "all", 0, 0, 1, 0, ()))

    def test_zero_price_is_set_and_unselected_unpriced_place_is_excluded(self):
        free_museum = replace(self.museum, price=0)
        result = calculate_cost(
            currency="RUB",
            places=(self.kremlin, free_museum, self.cafe),
            fixed_ids=frozenset({self.museum.id}),
            active_count=3,
        )

        self.assertEqual(result, Cost("RUB", "fixed", 0, 0, 3, 0, (free_museum,)))

    def test_fixed_places_keep_input_order_and_count_each_missing_price(self):
        park = PlaceForCost(UUID(int=4), "Парк", None)
        result = calculate_cost(
            currency="RUB",
            places=(park, self.museum, self.cafe, self.kremlin),
            fixed_ids=frozenset({park.id, self.cafe.id, self.kremlin.id}),
            active_count=3,
        )

        self.assertEqual(
            result, Cost("RUB", "fixed", 500, 1500, 3, 2, (park, self.cafe, self.kremlin))
        )

    def test_recalculates_after_participant_leaves(self):
        before = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=self.fixed_ids, active_count=3
        )
        after = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=self.fixed_ids, active_count=2
        )

        selected = (self.kremlin, self.cafe)
        self.assertEqual(before, Cost("RUB", "fixed", 500, 1500, 3, 1, selected))
        self.assertEqual(after, Cost("RUB", "fixed", 500, 1000, 2, 1, selected))

    def test_recalculates_after_price_changes(self):
        updated_places = (replace(self.kremlin, price=700), self.museum, self.cafe)
        before = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=frozenset(), active_count=3
        )
        after = calculate_cost(
            currency="RUB", places=updated_places, fixed_ids=frozenset(), active_count=3
        )

        self.assertEqual(before, Cost("RUB", "all", 1500, 4500, 3, 1, self.places))
        self.assertEqual(after, Cost("RUB", "all", 1700, 5100, 3, 1, updated_places))

    def test_recalculates_after_place_is_added(self):
        updated_places = self.places + (PlaceForCost(UUID(int=4), "Парк", 200),)
        before = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=frozenset(), active_count=3
        )
        after = calculate_cost(
            currency="RUB", places=updated_places, fixed_ids=frozenset(), active_count=3
        )

        self.assertEqual(before, Cost("RUB", "all", 1500, 4500, 3, 1, self.places))
        self.assertEqual(after, Cost("RUB", "all", 1700, 5100, 3, 1, updated_places))

    def test_recalculates_after_list_is_fixed(self):
        before = calculate_cost(
            currency="RUB", places=self.places, fixed_ids=frozenset(), active_count=3
        )
        after = calculate_cost(
            currency="RUB",
            places=self.places,
            fixed_ids=frozenset({self.museum.id}),
            active_count=3,
        )

        self.assertEqual(before, Cost("RUB", "all", 1500, 4500, 3, 1, self.places))
        self.assertEqual(after, Cost("RUB", "fixed", 1000, 3000, 3, 0, (self.museum,)))

    def test_supports_maximum_price_places_and_participants(self):
        places = tuple(
            PlaceForCost(UUID(int=i), f"Место {i}", 10_000_000) for i in range(1, 101)
        )
        result = calculate_cost(
            currency="RUB", places=places, fixed_ids=frozenset(), active_count=30
        )

        self.assertEqual(
            result, Cost("RUB", "all", 1_000_000_000, 30_000_000_000, 30, 0, places)
        )
