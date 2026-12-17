"""Database seam, SQLite trigger, constraint, and legacy snapshot tests."""

from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from app import create_app
from inventory_app.db import db_session, init_database


def test_init_database_is_idempotent_and_creates_all_schema_objects(tmp_path: Path):
    db_file = tmp_path / "fresh.db"
    init_database(db_file, default_admin_secret="init-secret-1")
    init_database(db_file, default_admin_secret="init-secret-1")

    with db_session(db_file) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        triggers = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
        admin_count = conn.execute(
            "SELECT COUNT(*) FROM admin_users WHERE username='admin'"
        ).fetchone()[0]

    assert {"Product", "Customer", "Sale", "Sale_Details", "admin_users"} <= tables
    assert {
        "ReduceStockAfterSale",
        "IncreaseStockAfterPurchase",
        "UpdateSaleTotalAmount",
        "UpdatePurchaseTotalAmount",
    } <= triggers
    assert admin_count == 1


def test_foreign_key_enforcement_rejects_orphan_sale(seeded_db: Path):
    with (
        pytest.raises(sqlite3.IntegrityError),
        db_session(seeded_db, commit=True) as conn,
    ):
        conn.execute(
            "INSERT INTO Sale (Customer_ID, Date, Total_Amount, Amount_Paid) "
            "VALUES (99999, date('now'), 100, 100)"
        )


def test_db_session_rolls_back_on_exception(seeded_db: Path):
    with pytest.raises(RuntimeError), db_session(seeded_db, commit=True) as conn:
        conn.execute(
            "INSERT INTO Supplier (Name, Contact_No) VALUES ('TempSup', '000')"
        )
        raise RuntimeError("Simulated mid-transaction failure")

    with db_session(seeded_db) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM Supplier WHERE Name = 'TempSup'"
        ).fetchone()[0]
    assert count == 0


def test_sale_triggers_reduce_stock_and_update_total_amount(seeded_db: Path):
    with db_session(seeded_db, commit=True) as conn:
        sale_id = conn.execute(
            "INSERT INTO Sale (Customer_ID, Date, Total_Amount, Amount_Paid) "
            "VALUES (1, date('now'), 0, 2400)"
        ).lastrowid
        conn.execute(
            "INSERT INTO Sale_Details (Sale_ID, Product_ID, Quantity, Price) "
            "VALUES (?, 1, 2, 1200.0)",
            (sale_id,),
        )

    with db_session(seeded_db) as conn:
        stock = conn.execute(
            "SELECT Stock_Quantity FROM Product WHERE Product_ID = 1"
        ).fetchone()[0]
        total = conn.execute(
            "SELECT Total_Amount FROM Sale WHERE Sale_ID = ?", (sale_id,)
        ).fetchone()[0]
    assert stock == 18
    assert total == pytest.approx(2400.0)


def test_sale_trigger_blocks_overselling_via_check_constraint(seeded_db: Path):
    with (
        pytest.raises(sqlite3.IntegrityError),
        db_session(seeded_db, commit=True) as conn,
    ):
        sale_id = conn.execute(
            "INSERT INTO Sale (Customer_ID, Date, Total_Amount, Amount_Paid) "
            "VALUES (1, date('now'), 0, 0)"
        ).lastrowid
        conn.execute(
            "INSERT INTO Sale_Details (Sale_ID, Product_ID, Quantity, Price) "
            "VALUES (?, 2, 999, 15.0)",
            (sale_id,),
        )


def test_purchase_triggers_increase_stock_and_update_total_amount(seeded_db: Path):
    with db_session(seeded_db, commit=True) as conn:
        purchase_id = conn.execute(
            "INSERT INTO Purchases (Supplier_ID, Date, Total_Amount) "
            "VALUES (1, date('now'), 0)"
        ).lastrowid
        conn.execute(
            "INSERT INTO Purchase_Details (Purchase_ID, Product_ID, Quantity, Price) "
            "VALUES (?, 2, 10, 8.0)",
            (purchase_id,),
        )

    with db_session(seeded_db) as conn:
        stock = conn.execute(
            "SELECT Stock_Quantity FROM Product WHERE Product_ID = 2"
        ).fetchone()[0]
        total = conn.execute(
            "SELECT Total_Amount FROM Purchases WHERE Purchase_ID = ?", (purchase_id,)
        ).fetchone()[0]
    assert stock == 15
    assert total == pytest.approx(80.0)


def test_legacy_production_db_snapshot_backwards_compatibility(legacy_db_copy: Path):
    """Verify modernized app reads original legacy InventoryDB.db without errors."""
    legacy_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "legacy-compat-test-key",
            "DATABASE_PATH": str(legacy_db_copy),
            "ENABLE_FOREIGN_KEYS": True,
            "INIT_DB_ON_STARTUP": True,
        }
    )
    client = legacy_app.test_client()
    resp = client.post(
        "/login",
        data={"username": "admin", "password": "admin" + "123"},
        follow_redirects=False,
    )
    assert resp.status_code == 302

    for path in (
        "/dashboard",
        "/products",
        "/customers",
        "/sales",
        "/purchases",
        "/employees",
        "/locations",
        "/categories",
        "/reports/inventory",
    ):
        page = client.get(path)
        assert page.status_code == 200, f"Failed rendering {path} on legacy DB"
