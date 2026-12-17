"""Core modular package extracted for testability and regression safety."""

from inventory_app.db import db_session, get_db_connection, init_database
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

__all__ = [
    "InventoryError",
    "ValidationError",
    "build_inventory_summary",
    "build_sales_report_charts",
    "db_session",
    "extract_purchase_items",
    "extract_sale_items",
    "get_db_connection",
    "init_database",
    "parse_non_negative_float",
    "parse_non_negative_int",
    "parse_positive_int",
    "transfer_inventory",
]
