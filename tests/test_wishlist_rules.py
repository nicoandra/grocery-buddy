import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from grocery.models import LocalOfferInput, WishlistRule
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist import SQLiteWishlistStore
from grocery.wishlist_rules import WishlistRuleService


class WishlistRuleServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "watchlist.sqlite3"
        self.store = SQLiteWishlistStore(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_offer_total_for_only_minimum_quantity_cannot_match_larger_intended_quantity(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        rule = WishlistRule(method="target_total", threshold_minor=1000, currency="CAD")
        self.store.add_or_update_item(
            "metro", "00123", 4, mode="when_convenient", rules=(rule,)
        )
        batch = self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        result = WishlistRuleService(self.store).evaluate_item("metro", "00123")

        self.assertEqual(batch.offers[0].intended_quantity, 6)
        self.assertFalse(result.ready)
        self.assertEqual(result.matching_rules, ())

    def test_latest_stored_observation_wins_over_a_later_timestamp(self):
        monitor = SQLiteMonitorStore(self.database_path)
        prior_time = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
        first_time = datetime(2025, 4, 2, 12, tzinfo=timezone.utc)
        second_time = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        product = {
            "code": "00123",
            "name": "Apples",
            "size": "500 g",
            "is_weighted": False,
        }
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "15.00"}]},
            observed_at=prior_time,
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "10.00"}]},
            observed_at=first_time,
        )
        first_observation = monitor.price_history("00123")[-1]
        rules = (
            WishlistRule(method="target_total", threshold_minor=900, currency="CAD"),
            WishlistRule(method="savings", threshold_minor=300, currency="CAD"),
        )
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=rules
        )
        self.store.save_offer_batch(
            "metro",
            "00123",
            first_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=first_time + timedelta(minutes=1),
        )
        service = WishlistRuleService(self.store)
        self.assertTrue(service.evaluate_item("metro", "00123").ready)

        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{**product, "price": "12.00"}]},
            observed_at=second_time,
        )
        second_observation = next(
            observation
            for observation in monitor.price_history("00123")
            if observation["observed_at"] == "2025-04-01T12:00:00Z"
        )
        without_current_batch = service.evaluate_item("metro", "00123")

        self.assertGreater(second_observation["id"], first_observation["id"])
        self.assertFalse(without_current_batch.ready)
        self.assertEqual(without_current_batch.matching_rules, ())

        self.store.save_offer_batch(
            "metro",
            "00123",
            second_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=850,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=second_time + timedelta(minutes=1),
        )
        with_current_batch = service.evaluate_item("metro", "00123")
        self.assertTrue(with_current_batch.ready)
        self.assertEqual(len(with_current_batch.new_alerts), 2)
        self.assertEqual(
            {alert.observation_id for alert in with_current_batch.new_alerts},
            {second_observation["id"]},
        )

        history_rule = WishlistRule(
            method="history_drop", threshold_minor=300, currency="CAD"
        )
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=(history_rule,)
        )
        history_result = service.evaluate_item("metro", "00123")

        self.assertTrue(history_result.ready)
        self.assertEqual(history_result.matching_rules[0].observation_id, second_observation["id"])
        self.assertEqual(history_result.matching_rules[0].observed_at, "2025-04-01T12:00:00Z")
        self.assertEqual(
            history_result.matching_rules[0].details["prior_observation_id"],
            monitor.price_history("00123")[0]["id"],
        )
        self.assertEqual(
            history_result.matching_rules[0].details["prior_price_minor"], 1500
        )

    def test_only_the_batch_for_newest_observation_is_current_and_later_observation_alerts(self):
        monitor = SQLiteMonitorStore(self.database_path)
        first_time = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=first_time,
        )
        first_observation = monitor.price_history("00123")[0]
        rule = WishlistRule(method="target_total", threshold_minor=900, currency="CAD")
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=(rule,)
        )
        first_batch = self.store.save_offer_batch(
            "metro",
            "00123",
            first_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=first_time + timedelta(minutes=1),
        )
        service = WishlistRuleService(self.store)
        first_result = service.evaluate_item("metro", "00123")

        second_time = first_time + timedelta(days=1)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "11.00"}]},
            observed_at=second_time,
        )
        second_observation = monitor.price_history("00123")[-1]
        without_current_batch = service.evaluate_item("metro", "00123")
        self.assertEqual(self.store.list_offer_batches("metro", "00123"), [first_batch])

        second_batch = self.store.save_offer_batch(
            "metro",
            "00123",
            second_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=850,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=second_time + timedelta(minutes=1),
        )
        with_current_batch = service.evaluate_item("metro", "00123")

        self.assertTrue(first_result.ready)
        self.assertFalse(without_current_batch.ready)
        self.assertEqual(without_current_batch.matching_rules, ())
        self.assertTrue(with_current_batch.ready)
        self.assertEqual([batch.batch_id for batch in self.store.list_offer_batches("metro", "00123")], [1, 2])
        self.assertEqual(
            [alert.observation_id for alert in service.list_alerts("metro", "00123")],
            [first_observation["id"], second_observation["id"]],
        )
        self.assertEqual(len(with_current_batch.new_alerts), 1)

    def test_history_drop_rejects_missing_price_and_unknown_quantity_basis(self):
        monitor = SQLiteMonitorStore(self.database_path)
        first_time = datetime(2025, 3, 1, 12, tzinfo=timezone.utc)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "00123", "name": "Apples", "price": "15.00",
                "size": "500 g", "is_weighted": False,
            }]},
            observed_at=first_time,
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "00123", "name": "Apples", "size": "500 g",
                "is_weighted": False,
            }]},
            observed_at=first_time + timedelta(days=1),
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00456", "name": "Pears", "price": "15.00"}]},
            observed_at=first_time,
        )
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00456", "name": "Pears", "price": "12.00"}]},
            observed_at=first_time + timedelta(days=1),
        )
        rule = WishlistRule(method="history_drop", threshold_minor=0, currency="CAD")
        self.store.add_or_update_item(
            "metro", "00123", 1, mode="when_convenient", rules=(rule,)
        )
        self.store.add_or_update_item(
            "metro", "00456", 1, mode="when_convenient", rules=(rule,)
        )

        service = WishlistRuleService(self.store)

        self.assertFalse(service.evaluate_item("metro", "00123").ready)
        self.assertFalse(service.evaluate_item("metro", "00456").ready)
        self.assertEqual(service.list_alerts("metro", "00123"), [])
        self.assertEqual(service.list_alerts("metro", "00456"), [])

    def test_history_drop_includes_exact_90_day_boundary_and_uses_highest_comparable_prior(self):
        monitor = SQLiteMonitorStore(self.database_path)
        observations = (
            (datetime(2024, 12, 31, 12, tzinfo=timezone.utc), "99.00", "500 g"),
            (datetime(2025, 1, 1, 12, tzinfo=timezone.utc), "15.00", "500 g"),
            (datetime(2025, 3, 15, 12, tzinfo=timezone.utc), "13.00", "500 g"),
            (datetime(2025, 3, 20, 12, tzinfo=timezone.utc), "90.00", "1 kg"),
            (datetime(2025, 3, 22, 12, tzinfo=timezone.utc), None, "500 g"),
            (datetime(2025, 4, 1, 12, tzinfo=timezone.utc), "100.00", "500 g"),
            (datetime(2025, 4, 1, 12, tzinfo=timezone.utc), "12.00", "500 g"),
        )
        for observed_at, price, size in observations:
            product = {"code": "00123", "name": "Apples", "size": size, "is_weighted": False}
            if price is not None:
                product["price"] = price
            monitor.ingest_response(
                "view_favorites", {"favorites": [product]}, observed_at=observed_at
            )
        rules = (
            WishlistRule(method="history_drop", threshold_minor=300, currency="CAD"),
            WishlistRule(method="history_drop", threshold_minor=301, currency="CAD"),
            WishlistRule(method="history_drop", threshold_percent=Decimal("20")),
            WishlistRule(method="history_drop", threshold_percent=Decimal("20.1")),
            WishlistRule(method="history_drop", threshold_minor=300, currency="USD"),
        )
        self.store.add_or_update_item(
            "metro", "00123", 1, mode="when_convenient", rules=rules
        )

        result = WishlistRuleService(self.store).evaluate_item("metro", "00123")

        self.assertTrue(result.ready)
        self.assertEqual([match.rule for match in result.matching_rules], [rules[0], rules[2]])
        self.assertEqual(result.matching_rules[0].details["prior_price_minor"], 1500)
        self.assertEqual(result.matching_rules[0].details["current_price_minor"], 1200)
        self.assertEqual(result.matching_rules[0].details["drop_minor"], 300)
        self.assertEqual(len(result.new_alerts), 2)

    def test_savings_uses_derived_quantity_and_exact_amount_or_percentage_threshold(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        rules = (
            WishlistRule(method="savings", threshold_minor=300, currency="CAD"),
            WishlistRule(method="savings", threshold_minor=301, currency="CAD"),
            WishlistRule(method="savings", threshold_percent=Decimal("25")),
            WishlistRule(method="savings", threshold_percent=Decimal("25.1")),
            WishlistRule(method="target_total", threshold_minor=900, currency="CAD"),
            WishlistRule(method="target_total", threshold_minor=900, currency="USD"),
            WishlistRule(
                method="target_total", threshold_minor=900, currency="CAD", enabled=False
            ),
        )
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=rules
        )
        self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        result = WishlistRuleService(self.store).evaluate_item("metro", "00123")

        self.assertTrue(result.ready)
        self.assertEqual(
            [match.rule for match in result.matching_rules],
            [rules[0], rules[2], rules[4]],
        )
        self.assertEqual(len(result.new_alerts), 3)
        self.assertEqual(result.matching_rules[0].details["baseline_total_minor"], 1200)
        self.assertEqual(result.matching_rules[0].details["saving_minor"], 300)
        self.assertEqual(result.matching_rules[0].details["intended_quantity"], 3)

    def test_savings_percentage_comparison_does_not_round_intermediate_values(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        rules = (
            WishlistRule(
                method="savings",
                threshold_percent=Decimal("25.000000000000000000000000000001"),
            ),
            WishlistRule(method="savings", threshold_percent=Decimal("25")),
        )
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=rules
        )
        self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=9_000_000_000_000_000_000,
                single_unit_baseline_minor=4_000_000_000_000_000_000,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        result = WishlistRuleService(self.store).evaluate_item("metro", "00123")

        self.assertEqual([match.rule for match in result.matching_rules], [rules[1]])

    def test_add_now_is_ready_without_repeated_rule_alerts(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        rule = WishlistRule(method="target_total", threshold_minor=900, currency="CAD")
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=(rule,)
        )
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="add_now", rules=(rule,)
        )
        self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        service = WishlistRuleService(self.store)
        result = service.evaluate_item("metro", "00123")

        self.assertTrue(result.ready)
        self.assertEqual(result.matching_rules, ())
        self.assertEqual(result.new_alerts, ())
        self.assertEqual(service.list_alerts("metro", "00123"), [])
        self.assertEqual(self.store.latest_rule_set("metro", "00123"), (rule,))

    def test_valid_batch_after_other_offer_state_is_ready_and_monitor_data_is_unchanged(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [
                {"code": "00123", "name": "Apples", "price": "12.00"},
                {"code": "00456", "name": "Pears", "price": "8.00"},
            ]},
            observed_at=observed_at,
        )
        first_observation = monitor.price_history("00123")[0]
        second_observation = monitor.price_history("00456")[0]
        initial_sources = monitor.list_monitored_products()
        first_history = monitor.price_history("00123")
        second_history = monitor.price_history("00456")
        rule = WishlistRule(method="target_total", threshold_minor=900, currency="CAD")
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=(rule,)
        )
        self.store.add_or_update_item(
            "metro", "00456", 2, mode="when_convenient", rules=(rule,)
        )
        self.store.add_or_update_item("duff", "00456", 2)
        first_batch = self.store.save_offer_batch(
            "metro",
            "00123",
            first_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )
        valid_batch = self.store.save_offer_batch(
            "metro",
            "00456",
            second_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=850,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=2),
        )

        self.assertEqual((first_batch.batch_id, valid_batch.batch_id), (1, 2))
        evaluation = WishlistRuleService(self.store).evaluate_item("metro", "00456")
        self.assertTrue(evaluation.ready)
        self.assertEqual(monitor.list_monitored_products(), initial_sources)
        self.assertEqual(monitor.price_history("00123"), first_history)
        self.assertEqual(monitor.price_history("00456"), second_history)

    def test_matching_target_rule_is_ready_and_alert_is_deduplicated(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        rule = WishlistRule(method="target_total", threshold_minor=900, currency="CAD")
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=(rule,)
        )
        self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        service = WishlistRuleService(self.store)
        first = service.evaluate_item("metro", "00123")
        repeated = service.evaluate_item("metro", "00123")

        self.assertTrue(first.ready)
        self.assertEqual(len(first.matching_rules), 1)
        self.assertEqual(len(first.new_alerts), 1)
        self.assertEqual(first.new_alerts[0].observation_id, observation["id"])
        self.assertEqual(first.new_alerts[0].details["intended_quantity"], 3)
        self.assertEqual(repeated.new_alerts, ())
        self.assertEqual(len(service.list_alerts("metro", "00123")), 1)
        reopened_service = WishlistRuleService(SQLiteWishlistStore(self.database_path))
        self.assertEqual(len(reopened_service.list_alerts("metro", "00123")), 1)

    def test_readiness_can_be_rechecked_without_persisting_alerts(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "000123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("000123")[0]
        rule = WishlistRule(method="target_total", threshold_minor=900, currency="CAD")
        self.store.add_or_update_item(
            "metro", "000123", 2, mode="when_convenient", rules=(rule,)
        )
        self.store.save_offer_batch(
            "metro",
            "000123",
            observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        result = WishlistRuleService(self.store).evaluate_item(
            "metro", "000123", persist_alerts=False
        )

        self.assertTrue(result.ready)
        self.assertEqual(len(result.matching_rules), 1)
        self.assertEqual(result.new_alerts, ())
        self.assertEqual(self.store.list_ready_alerts("metro", "000123"), [])


if __name__ == "__main__":
    unittest.main()
