import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from grocery.models import (
    LocalOfferBatch,
    LocalOfferDetail,
    LocalOfferInput,
    ReadyAlert,
    WishlistItem,
    WishlistRule,
)
from grocery.storage import SQLiteMonitorStore
from grocery.wishlist import SQLiteWishlistStore


class WishlistPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "watchlist.sqlite3"
        self.store = SQLiteWishlistStore(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_conditional_mode_and_latest_rule_set_persist_for_exact_identity(self):
        rules = (
            WishlistRule(method="target_total", threshold_minor=900, currency="CAD"),
            WishlistRule(method="savings", threshold_percent=Decimal("25")),
        )
        self.store.add_or_update_item(
            "metro", "00123", 2, mode="when_convenient", rules=rules
        )

        reopened = SQLiteWishlistStore(self.database_path)
        self.assertEqual(
            reopened.list_items(),
            [WishlistItem(
                store="metro",
                product_code="00123",
                desired_quantity=2,
                mode="when_convenient",
                rules=rules,
            )],
        )
        self.assertEqual(reopened.latest_rule_set("metro", "00123"), rules)
        self.assertIsNone(reopened.latest_rule_set("duff", "00123"))
        latest_rules = (
            WishlistRule(method="history_drop", threshold_percent=Decimal("15")),
        )
        reopened.add_or_update_item(
            "metro", "00123", 3, mode="when_convenient", rules=latest_rules
        )
        self.assertEqual(reopened.latest_rule_set("metro", "00123"), latest_rules)
        self.assertEqual(reopened.get_item("metro", "00123").desired_quantity, 3)

    def test_offer_batch_is_timestamped_and_linked_to_exact_observation(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "00123",
                "name": "Apples",
                "price": "12.00",
                "size": "500 g",
                "is_weighted": False,
            }]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        self.store.add_or_update_item("metro", "00123", 2)

        batch = self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [
                LocalOfferInput(
                    minimum_quantity=3,
                    offer_total_quantity=3,
                    offer_total_minor=900,
                    single_unit_baseline_minor=400,
                    currency="CAD",
                ),
                LocalOfferInput(
                    minimum_quantity=2,
                    offer_total_quantity=2,
                    offer_total_minor=1000,
                    single_unit_baseline_minor=400,
                    currency="CAD",
                ),
            ],
            recorded_at=observed_at + timedelta(minutes=1),
        )

        expected = LocalOfferBatch(
            batch_id=1,
            store="metro",
            product_code="00123",
            observation_id=observation["id"],
            recorded_at="2025-04-01T12:01:00Z",
            offers=(
                LocalOfferDetail(
                    position=0,
                    minimum_quantity=3,
                    intended_quantity=3,
                    offer_total_quantity=3,
                    offer_total_minor=900,
                    single_unit_baseline_minor=400,
                    currency="CAD",
                ),
                LocalOfferDetail(
                    position=1,
                    minimum_quantity=2,
                    intended_quantity=2,
                    offer_total_quantity=2,
                    offer_total_minor=1000,
                    single_unit_baseline_minor=400,
                    currency="CAD",
                ),
            ),
        )
        reopened = SQLiteWishlistStore(self.database_path)
        self.assertEqual(batch, expected)
        self.assertEqual(reopened.list_offer_batches("metro", "00123"), [expected])
        self.assertEqual(monitor.price_history("00123"), [observation])

        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00456", "name": "Pears", "price": "8.00"}]},
            observed_at=observed_at,
        )
        quantity_six_observation = monitor.price_history("00456")[0]
        self.store.add_or_update_item("metro", "00456", 4)
        quantity_six_batch = self.store.save_offer_batch(
            "metro",
            "00456",
            quantity_six_observation["id"],
            [LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=6,
                offer_total_minor=1800,
                single_unit_baseline_minor=400,
                currency="CAD",
            )],
            recorded_at=observed_at + timedelta(minutes=2),
        )
        self.assertEqual(quantity_six_batch.offers[0].intended_quantity, 6)

        second_observed_at = observed_at + timedelta(days=1)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{
                "code": "00123",
                "name": "Apples",
                "price": "11.00",
                "size": "500 g",
                "is_weighted": False,
            }]},
            observed_at=second_observed_at,
        )
        second_observation = monitor.price_history("00123")[-1]
        second_batch = self.store.save_offer_batch(
            "metro",
            "00123",
            second_observation["id"],
            [LocalOfferInput(
                minimum_quantity=1,
                offer_total_quantity=2,
                offer_total_minor=1100,
                single_unit_baseline_minor=500,
                currency="CAD",
            )],
            recorded_at=second_observed_at + timedelta(minutes=1),
        )
        self.assertEqual(
            SQLiteWishlistStore(self.database_path).list_offer_batches("metro", "00123"),
            [expected, second_batch],
        )

    def test_rejected_offer_writes_preserve_public_state_and_batch_counter(self):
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
        monitor_sources_before_wishlist = monitor.list_monitored_products()
        first_history_before_wishlist = monitor.price_history("00123")
        second_history_before_wishlist = monitor.price_history("00456")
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
        initial_items = self.store.list_items()
        initial_batches = self.store.list_offer_batches("metro", "00123")
        initial_sources = monitor_sources_before_wishlist
        initial_history = first_history_before_wishlist

        invalid_offers = (
            LocalOfferInput(
                minimum_quantity=0,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="CAD",
            ),
            LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=400,
                currency="cad",
            ),
            LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900.0,
                single_unit_baseline_minor=400,
                currency="CAD",
            ),
            LocalOfferInput(
                minimum_quantity=3,
                offer_total_quantity=3,
                offer_total_minor=900,
                single_unit_baseline_minor=None,
                currency="CAD",
            ),
        )
        for invalid_offer in invalid_offers:
            with self.assertRaises(ValueError):
                self.store.save_offer_batch(
                    "metro", "00456", second_observation["id"], [invalid_offer],
                    recorded_at=observed_at + timedelta(minutes=2),
                )
        with self.assertRaises(ValueError):
            self.store.save_offer_batch(
                "metro", "00456", second_observation["id"],
                [LocalOfferInput(
                    minimum_quantity=3,
                    offer_total_quantity=3,
                    offer_total_minor=900,
                    single_unit_baseline_minor=400,
                    currency="CAD",
                )],
                recorded_at=datetime(2025, 4, 1, 12),
            )
        with self.assertRaises(ValueError):
            self.store.save_offer_batch(
                "duff", "00456", second_observation["id"],
                [LocalOfferInput(
                    minimum_quantity=3,
                    offer_total_quantity=3,
                    offer_total_minor=900,
                    single_unit_baseline_minor=400,
                    currency="CAD",
                )],
                recorded_at=observed_at + timedelta(minutes=2),
            )
        with self.assertRaises(ValueError):
            self.store.add_or_update_item(
                "metro", "00123", 8, mode="when_convenient",
                rules=(WishlistRule(
                    method="savings", threshold_minor=200,
                    currency="CAD", threshold_percent=Decimal("10"),
                ),),
            )

        self.assertEqual(self.store.list_items(), initial_items)
        self.assertEqual(self.store.list_offer_batches("metro", "00123"), initial_batches)
        self.assertEqual(self.store.list_offer_batches("metro", "00456"), [])
        self.assertEqual(monitor.list_monitored_products(), initial_sources)
        self.assertEqual(monitor.price_history("00123"), initial_history)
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
        self.assertEqual(monitor.list_monitored_products(), initial_sources)
        self.assertEqual(monitor.price_history("00123"), initial_history)
        self.assertEqual(monitor.price_history("00456"), second_history_before_wishlist)

    def test_rejected_offer_batch_preserves_public_lists_and_batch_id(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        self.store.add_or_update_item("metro", "00123", 2)
        self.store.add_or_update_item("duff", "00123", 2)

        items_before = self.store.list_items()
        metro_batches_before = self.store.list_offer_batches("metro", "00123")
        duff_batches_before = self.store.list_offer_batches("duff", "00123")
        metro_alerts_before = self.store.list_ready_alerts("metro", "00123")
        duff_alerts_before = self.store.list_ready_alerts("duff", "00123")
        offer = LocalOfferInput(
            minimum_quantity=3,
            offer_total_quantity=3,
            offer_total_minor=900,
            single_unit_baseline_minor=400,
            currency="CAD",
        )

        with self.assertRaises(ValueError):
            self.store.save_offer_batch(
                "duff",
                "00123",
                observation["id"],
                [offer],
                recorded_at=observed_at + timedelta(minutes=1),
            )

        self.assertEqual(self.store.list_items(), items_before)
        self.assertEqual(self.store.list_offer_batches("metro", "00123"), metro_batches_before)
        self.assertEqual(self.store.list_offer_batches("duff", "00123"), duff_batches_before)
        self.assertEqual(self.store.list_ready_alerts("metro", "00123"), metro_alerts_before)
        self.assertEqual(self.store.list_ready_alerts("duff", "00123"), duff_alerts_before)

        valid_batch = self.store.save_offer_batch(
            "metro",
            "00123",
            observation["id"],
            [offer],
            recorded_at=observed_at + timedelta(minutes=1),
        )
        self.assertEqual(valid_batch.batch_id, 1)

    def test_legacy_wishlist_rows_survive_additive_schema_migration(self):
        legacy_path = Path(self.temporary_directory.name) / "legacy.sqlite3"
        with sqlite3.connect(legacy_path) as connection:
            connection.execute(
                """CREATE TABLE wishlist_item (
                       store TEXT NOT NULL, product_code TEXT NOT NULL,
                       desired_quantity INTEGER NOT NULL,
                       PRIMARY KEY (store, product_code))"""
            )
            connection.execute(
                "INSERT INTO wishlist_item VALUES ('metro', '00123', 2)"
            )

        migrated = SQLiteWishlistStore(legacy_path)

        self.assertEqual(
            migrated.list_items(),
            [WishlistItem(
                store="metro", product_code="00123", desired_quantity=2,
                mode="add_now", rules=(),
            )],
        )

    def test_ready_alert_records_persist_and_deduplicate_through_public_api(self):
        observed_at = datetime(2025, 4, 1, 12, tzinfo=timezone.utc)
        monitor = SQLiteMonitorStore(self.database_path)
        monitor.ingest_response(
            "view_favorites",
            {"favorites": [{"code": "00123", "name": "Apples", "price": "12.00"}]},
            observed_at=observed_at,
        )
        observation = monitor.price_history("00123")[0]
        rule = WishlistRule(method="target_total", threshold_minor=900, currency="CAD")
        candidate = ReadyAlert(
            alert_id=None,
            store="metro",
            product_code="00123",
            rule=rule,
            rule_key="target-total-rule-0",
            observation_id=observation["id"],
            observed_at=observation["observed_at"],
            details={"offer_total_minor": 900, "intended_quantity": 3},
        )

        inserted = self.store.record_ready_alerts([candidate])
        self.assertEqual(len(inserted), 1)
        self.assertIsNotNone(inserted[0].alert_id)
        reopened = SQLiteWishlistStore(self.database_path)
        self.assertEqual(reopened.list_ready_alerts("metro", "00123"), inserted)
        self.assertEqual(reopened.record_ready_alerts([candidate]), [])
        self.assertEqual(reopened.list_ready_alerts("metro", "00123"), inserted)
        self.assertEqual(reopened.list_ready_alerts("duff", "00123"), [])


if __name__ == "__main__":
    unittest.main()
