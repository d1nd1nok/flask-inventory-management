"""Unit tests for extracted domain validators, form parsers, charts, and transfers."""

from __future__ import annotations

import pytest
from werkzeug.datastructures import MultiDict

from inventory_app.db import db_session
from inventory_app.services import (
    InventoryError,
    ValidationError,
    build_inventory_summary,
    build_sales_report_charts,
    extract_purchase_items,
    extract_sale_items,
    parse_non_negative_float,
    parse_non_negative_int,
    parse_positive_int,
    transfer_inventory,
)


class TestNumericValidators:
    def test_parse_positive_int_valid(self):
        assert parse_positive_int("42", "qty") == 42
        assert parse_positive_int(1, "qty") == 1

    @pytest.mark.parametrize("raw", ["0", "-5", "abc", None, ""])
    def test_parse_positive_int_invalid(self, raw):
        with pytest.raises(ValidationError):
            parse_positive_int(raw, "qty")

    def test_parse_non_negative_int_valid(self):
        assert parse_non_negative_int("0", "stock") == 0
        assert parse_non_negative_int("15", "stock") == 15

    @pytest.mark.parametrize("raw", ["-1", "3.5", "bad", None])
    def test_parse_non_negative_int_invalid(self, raw):
        with pytest.raises(ValidationError):
            parse_non_negative_int(raw, "stock")

    def test_parse_non_negative_float_valid(self):
        assert parse_non_negative_float("0", "price") == 0.0
        assert parse_non_negative_float("19.95", "price") == pytest.approx(19.95)

    @pytest.mark.parametrize("raw", ["-0.01", "nan_text", None])
    def test_parse_non_negative_float_invalid(self, raw):
        with pytest.raises(ValidationError):
            parse_non_negative_float(raw, "price")


class TestFormItemParsers:
    def test_extract_sale_items_indexed_js_format(self):
        form = {
            "product_id[0]": "1",
            "quantity[0]": "3",
            "price[0]": "120.50",
            "product_id[1]": "2",
            "quantity[1]": "1",
            "price[1]": "15.00",
        }
        items = extract_sale_items(form)
        assert len(items) == 2
        assert items[0].product_id == 1
        assert items[0].quantity == 3
        assert items[0].price == pytest.approx(120.5)

    def test_extract_sale_items_bracket_list_format(self):
        form = MultiDict(
            [
                ("product_id[]", "1"),
                ("quantity[]", "2"),
                ("price[]", "50"),
            ]
        )
        items = extract_sale_items(form)
        assert len(items) == 1
        assert items[0].quantity == 2

    def test_extract_sale_items_rejects_negative_quantity(self):
        form = {"product_id[0]": "1", "quantity[0]": "-2", "price[0]": "10"}
        with pytest.raises(ValidationError):
            extract_sale_items(form)

    def test_extract_purchase_items_indexed_js_regression(self):
        """Regression test for legacy bug: purchases/new.html sends indexed keys."""
        form = {
            "product_id[0]": "1",
            "quantity[0]": "10",
            "price[0]": "900.0",
            "location_id[0]": "2",
        }
        items = extract_purchase_items(form)
        assert len(items) == 1
        assert items[0].product_id == 1
        assert items[0].quantity == 10
        assert items[0].location_id == 2

    def test_extract_purchase_items_legacy_bracket_format(self):
        form = MultiDict(
            [
                ("product_id[]", "2"),
                ("quantity[]", "5"),
                ("price[]", "7.5"),
                ("location_id[]", ""),
            ]
        )
        items = extract_purchase_items(form)
        assert len(items) == 1
        assert items[0].location_id is None

    def test_extract_items_plain_dict_empty_returns_empty(self):
        assert extract_sale_items({}) == []
        assert extract_purchase_items({}) == []


class TestTransferService:
    def test_transfer_creates_destination_row_and_logs_history(self, seeded_db):
        with db_session(seeded_db) as conn:
            transfer_inventory(
                conn, product_id=1, from_location=1, to_location=2, quantity=4
            )
            src_qty = conn.execute(
                "SELECT Quantity FROM Product_Inventory "
                "WHERE Product_ID = 1 AND Location_ID = 1"
            ).fetchone()["Quantity"]
            dst_qty = conn.execute(
                "SELECT Quantity FROM Product_Inventory "
                "WHERE Product_ID = 1 AND Location_ID = 2"
            ).fetchone()["Quantity"]
            transfers = conn.execute(
                "SELECT COUNT(*) FROM Inventory_Transfers WHERE Product_ID = 1"
            ).fetchone()[0]

        assert src_qty == 11
        assert dst_qty == 4
        assert transfers == 1

    def test_transfer_accumulates_existing_destination_row(self, seeded_db):
        with db_session(seeded_db) as conn:
            transfer_inventory(
                conn, product_id=1, from_location=1, to_location=2, quantity=3
            )
            transfer_inventory(
                conn, product_id=1, from_location=1, to_location=2, quantity=2
            )
            dst_qty = conn.execute(
                "SELECT Quantity FROM Product_Inventory "
                "WHERE Product_ID = 1 AND Location_ID = 2"
            ).fetchone()["Quantity"]
        assert dst_qty == 5

    def test_transfer_rejects_insufficient_stock(self, seeded_db):
        with db_session(seeded_db) as conn, pytest.raises(InventoryError):
            transfer_inventory(
                conn, product_id=1, from_location=1, to_location=2, quantity=999
            )

    def test_transfer_rejects_same_source_and_destination(self, seeded_db):
        with db_session(seeded_db) as conn, pytest.raises(ValidationError):
            transfer_inventory(
                conn, product_id=1, from_location=1, to_location=1, quantity=1
            )

    def test_transfer_rejects_non_positive_quantity(self, seeded_db):
        with db_session(seeded_db) as conn, pytest.raises(ValidationError):
            transfer_inventory(
                conn, product_id=1, from_location=1, to_location=2, quantity=-5
            )


class TestReportingHelpers:
    def test_build_sales_report_charts_handles_uncategorized(self):
        daily = [{"Date": "2026-12-01", "Daily_Total": 250.0}]
        categories = [
            {"Category": "Electronics", "Total_Sales": 200.0},
            {"Category": None, "Total_Sales": 50.0},
        ]
        daily_chart, cat_chart = build_sales_report_charts(daily, categories)
        assert daily_chart["labels"] == ["2026-12-01"]
        assert daily_chart["datasets"][0]["data"] == [250.0]
        assert cat_chart["labels"] == ["Electronics", "Uncategorized"]
        assert cat_chart["datasets"][0]["data"] == [200.0, 50.0]

    def test_build_inventory_summary_aggregates_totals(self):
        inventory = [
            {
                "Category": "Electronics",
                "Stock_Quantity": 10,
                "Retail_Value": 1000.0,
                "Cost_Value": 700.0,
            },
            {
                "Category": "",
                "Stock_Quantity": 5,
                "Retail_Value": 50.0,
                "Cost_Value": 25.0,
            },
        ]
        locations = [{"Location_Name": "Main", "Total_Items": 15}]
        summary = build_inventory_summary(inventory, locations)
        assert summary["total_items"] == 15
        assert summary["total_retail_value"] == pytest.approx(1050.0)
        assert summary["total_cost_value"] == pytest.approx(725.0)
        assert summary["category_chart_data"]["labels"] == [
            "Electronics",
            "Uncategorized",
        ]
        assert summary["location_chart_data"]["datasets"][0]["data"] == [15]
