"""Domain services and pure helpers extracted from legacy routes for testability."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
import sqlite3
from typing import Any


class ValidationError(ValueError):
    """Raised when user-supplied input fails domain validation."""


class InventoryError(RuntimeError):
    """Raised when an inventory invariant (e.g., insufficient stock) is violated."""


@dataclass(frozen=True)
class SaleItem:
    product_id: int
    quantity: int
    price: float


@dataclass(frozen=True)
class PurchaseItem:
    product_id: int
    quantity: int
    price: float
    location_id: int | None


def parse_positive_int(raw: Any, field_name: str) -> int:
    """Parse an integer strictly greater than zero."""
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field_name} must be a valid integer") from exc
    if value <= 0:
        raise ValidationError(f"{field_name} must be greater than zero")
    return value


def parse_non_negative_int(raw: Any, field_name: str) -> int:
    """Parse an integer greater than or equal to zero."""
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field_name} must be a valid integer") from exc
    if value < 0:
        raise ValidationError(f"{field_name} cannot be negative")
    return value


def parse_non_negative_float(raw: Any, field_name: str) -> float:
    """Parse a floating-point number greater than or equal to zero."""
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field_name} must be a valid number") from exc
    if value < 0:
        raise ValidationError(f"{field_name} cannot be negative")
    return value


def _collect_indexed_field(form: Mapping[str, Any], prefix: str) -> dict[int, str]:
    pattern = re.compile(rf"^{re.escape(prefix)}\[(\d+)\]$")
    indexed: dict[int, str] = {}
    for key in form:
        match = pattern.match(key)
        if match:
            indexed[int(match.group(1))] = str(form[key]).strip()
    return indexed


def _extract_form_rows(form: Any, fields: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Normalize indexed (field[0]) or list (field[]) form payloads into row tuples."""
    indexed_primary = _collect_indexed_field(form, fields[0])
    if indexed_primary:
        indexed_maps = [_collect_indexed_field(form, name) for name in fields]
        return [
            tuple(mapping.get(idx, "") for mapping in indexed_maps)
            for idx in sorted(indexed_primary)
        ]

    getlist = getattr(form, "getlist", None)
    if getlist is None:
        return []

    columns = [getlist(f"{name}[]") for name in fields]
    row_count = len(columns[0])
    return [
        tuple(col[i] if i < len(col) else "" for col in columns)
        for i in range(row_count)
    ]


def extract_sale_items(form: Any) -> list[SaleItem]:
    """Extract validated sale line items supporting both indexed and [] form keys."""
    items: list[SaleItem] = []
    for raw_pid, raw_qty, raw_price in _extract_form_rows(
        form, ("product_id", "quantity", "price")
    ):
        if raw_pid and raw_qty and raw_price:
            items.append(
                SaleItem(
                    product_id=parse_positive_int(raw_pid, "product_id"),
                    quantity=parse_positive_int(raw_qty, "quantity"),
                    price=parse_non_negative_float(raw_price, "price"),
                )
            )
    return items


def extract_purchase_items(form: Any) -> list[PurchaseItem]:
    """Extract purchase items supporting both JS indexed keys and legacy [] keys."""
    items: list[PurchaseItem] = []
    for raw_pid, raw_qty, raw_price, raw_loc in _extract_form_rows(
        form, ("product_id", "quantity", "price", "location_id")
    ):
        if raw_pid and raw_qty and raw_price:
            loc_id = parse_positive_int(raw_loc, "location_id") if raw_loc else None
            items.append(
                PurchaseItem(
                    product_id=parse_positive_int(raw_pid, "product_id"),
                    quantity=parse_positive_int(raw_qty, "quantity"),
                    price=parse_non_negative_float(raw_price, "price"),
                    location_id=loc_id,
                )
            )
    return items


def transfer_inventory(
    conn: sqlite3.Connection,
    *,
    product_id: int,
    from_location: int,
    to_location: int,
    quantity: int,
) -> None:
    """Atomically move stock between two locations and record transfer history."""
    pid = parse_positive_int(product_id, "product_id")
    src = parse_positive_int(from_location, "from_location")
    dst = parse_positive_int(to_location, "to_location")
    qty = parse_positive_int(quantity, "quantity")

    if src == dst:
        raise ValidationError("Source and destination locations must be different")

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT Quantity FROM Product_Inventory
        WHERE Product_ID = ? AND Location_ID = ?
        """,
        (pid, src),
    )
    row = cursor.fetchone()
    if row is None or row["Quantity"] < qty:
        raise InventoryError("Not enough inventory at source location")

    with conn:
        cursor.execute(
            """
            UPDATE Product_Inventory
            SET Quantity = Quantity - ?
            WHERE Product_ID = ? AND Location_ID = ?
            """,
            (qty, pid, src),
        )
        cursor.execute(
            """
            SELECT COUNT(*) FROM Product_Inventory
            WHERE Product_ID = ? AND Location_ID = ?
            """,
            (pid, dst),
        )
        if cursor.fetchone()[0] > 0:
            cursor.execute(
                """
                UPDATE Product_Inventory
                SET Quantity = Quantity + ?
                WHERE Product_ID = ? AND Location_ID = ?
                """,
                (qty, pid, dst),
            )
        else:
            cursor.execute(
                """
                INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity)
                VALUES (?, ?, ?)
                """,
                (pid, dst, qty),
            )
        cursor.execute(
            """
            INSERT INTO Inventory_Transfers
                (Product_ID, From_Location_ID, To_Location_ID, Quantity, Date)
            VALUES (?, ?, ?, ?, date('now'))
            """,
            (pid, src, dst, qty),
        )


def build_sales_report_charts(
    daily_sales: list[Mapping[str, Any]],
    category_sales: list[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build Chart.js datasets for sales reporting views."""
    daily_chart = {
        "labels": [item["Date"] for item in daily_sales],
        "datasets": [
            {
                "label": "Daily Sales",
                "data": [item["Daily_Total"] for item in daily_sales],
                "backgroundColor": "rgba(75, 192, 192, 0.2)",
                "borderColor": "rgba(75, 192, 192, 1)",
                "borderWidth": 1,
            }
        ],
    }
    category_chart = {
        "labels": [item["Category"] or "Uncategorized" for item in category_sales],
        "datasets": [
            {
                "label": "Sales by Category",
                "data": [item["Total_Sales"] for item in category_sales],
                "backgroundColor": [
                    "rgba(255, 99, 132, 0.2)",
                    "rgba(54, 162, 235, 0.2)",
                    "rgba(255, 206, 86, 0.2)",
                    "rgba(75, 192, 192, 0.2)",
                    "rgba(153, 102, 255, 0.2)",
                    "rgba(255, 159, 64, 0.2)",
                ],
                "borderColor": [
                    "rgba(255, 99, 132, 1)",
                    "rgba(54, 162, 235, 1)",
                    "rgba(255, 206, 86, 1)",
                    "rgba(75, 192, 192, 1)",
                    "rgba(153, 102, 255, 1)",
                    "rgba(255, 159, 64, 1)",
                ],
                "borderWidth": 1,
            }
        ],
    }
    return daily_chart, category_chart


def build_inventory_summary(
    inventory: list[Mapping[str, Any]],
    location_summary: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compute valuation totals and Chart.js structures for inventory report."""
    total_retail_value = sum(item["Retail_Value"] for item in inventory)
    total_cost_value = sum(item["Cost_Value"] for item in inventory)
    total_items = sum(item["Stock_Quantity"] for item in inventory)

    category_data: dict[str, dict[str, float]] = {}
    for item in inventory:
        category = item["Category"] or "Uncategorized"
        bucket = category_data.setdefault(category, {"count": 0, "value": 0.0})
        bucket["count"] += item["Stock_Quantity"]
        bucket["value"] += item["Retail_Value"]

    category_chart = {
        "labels": list(category_data.keys()),
        "datasets": [
            {
                "label": "Stock Quantity",
                "data": [d["count"] for d in category_data.values()],
                "backgroundColor": "rgba(54, 162, 235, 0.2)",
                "borderColor": "rgba(54, 162, 235, 1)",
                "borderWidth": 1,
            }
        ],
    }
    location_chart = {
        "labels": [item["Location_Name"] for item in location_summary],
        "datasets": [
            {
                "label": "Items per Location",
                "data": [item["Total_Items"] for item in location_summary],
                "backgroundColor": "rgba(255, 159, 64, 0.2)",
                "borderColor": "rgba(255, 159, 64, 1)",
                "borderWidth": 1,
            }
        ],
    }
    return {
        "total_retail_value": total_retail_value,
        "total_cost_value": total_cost_value,
        "total_items": total_items,
        "category_chart_data": category_chart,
        "location_chart_data": location_chart,
    }
