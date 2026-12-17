"""Pytest fixtures providing isolated temporary databases and authenticated clients."""

from __future__ import annotations

from pathlib import Path
import shutil

import pytest

from app import create_app
from inventory_app.db import db_session

TEST_ADMIN_USER = "admin"
TEST_ADMIN_CRED = "test-suite-credential-991"


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """Return an isolated SQLite file path per test case."""
    return tmp_path / "test_inventory.db"


@pytest.fixture
def app(db_path: Path):
    """Create a Flask app configured against a clean temporary SQLite DB."""
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "pytest-isolated-session-key",
            "DATABASE_PATH": str(db_path),
            "ENABLE_FOREIGN_KEYS": True,
            "INIT_DB_ON_STARTUP": True,
            "ADMIN_DEFAULT_USERNAME": TEST_ADMIN_USER,
            "ADMIN_DEFAULT_SECRET": TEST_ADMIN_CRED,
        }
    )
    return application


@pytest.fixture
def client(app):
    """Unauthenticated Flask test client."""
    return app.test_client()


@pytest.fixture
def auth_client(client):
    """Authenticated Flask test client logged in as admin."""
    response = client.post(
        "/login",
        data={"username": TEST_ADMIN_USER, "password": TEST_ADMIN_CRED},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert "/dashboard" in response.headers["Location"]
    return client


@pytest.fixture
def seeded_db(app, db_path: Path) -> Path:
    """Populate realistic baseline domain records for transaction & report tests."""
    with db_session(db_path, commit=True) as conn:
        conn.execute(
            "INSERT INTO Customer (Customer_ID, Name, Type, Contact_Info) "
            "VALUES (1, 'Acme Retail', 'Retail', '+7-700-111-2233')"
        )
        conn.execute(
            "INSERT INTO Customer (Customer_ID, Name, Type, Contact_Info) "
            "VALUES (2, 'Global Wholesale', 'Wholesale', 'buyer@global.kz')"
        )
        conn.execute(
            "INSERT INTO Supplier (Supplier_ID, Name, Contact_No) "
            "VALUES (1, 'TechSupply Co', '+7-701-555-0100')"
        )
        conn.execute(
            "INSERT INTO Product "
            "(Product_ID, Name, Category, General_Retail_Price, "
            "General_Wholesale_Price, Stock_Quantity) "
            "VALUES (1, 'Laptop Pro', 'Electronics', 1200.0, 950.0, 20)"
        )
        conn.execute(
            "INSERT INTO Product "
            "(Product_ID, Name, Category, General_Retail_Price, "
            "General_Wholesale_Price, Stock_Quantity) "
            "VALUES (2, 'USB-C Cable', 'Accessories', 15.0, 8.0, 5)"
        )
        conn.execute(
            "INSERT INTO Inventory_Location (Location_ID, Location_Name) "
            "VALUES (1, 'Main Warehouse')"
        )
        conn.execute(
            "INSERT INTO Inventory_Location (Location_ID, Location_Name) "
            "VALUES (2, 'Downtown Store')"
        )
        conn.execute(
            "INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity) "
            "VALUES (1, 1, 15)"
        )
        conn.execute(
            "INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity) "
            "VALUES (2, 1, 5)"
        )
        conn.execute(
            "INSERT INTO Employees (Employee_ID, Name, Contact, Monthly_Salary) "
            "VALUES (1, 'Aida Kassymova', '+7-702-000-1234', 3500.0)"
        )
    return db_path


@pytest.fixture
def legacy_db_copy(tmp_path: Path) -> Path:
    """Copy the original committed legacy InventoryDB.db to a temp path."""
    source = Path(__file__).resolve().parent.parent / "InventoryDB.db"
    dest = tmp_path / "legacy_copy.db"
    shutil.copy2(source, dest)
    return dest
