"""Security and isolation regression tests verifying remediation of legacy risks."""

from __future__ import annotations

import importlib
from pathlib import Path
import sqlite3

import pytest

import app as app_module
from app import create_app


@pytest.mark.parametrize(
    "protected_path",
    [
        "/",
        "/dashboard",
        "/products",
        "/customers",
        "/suppliers",
        "/sales",
        "/purchases",
        "/locations",
        "/employees",
        "/categories",
        "/reports",
        "/reports/sales",
        "/reports/inventory",
        "/inventory/transfer",
        "/api/product/1",
        "/api/customer/1",
    ],
)
def test_protected_routes_require_authentication(client, protected_path: str):
    resp = client.get(protected_path, follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_search_endpoints_are_safe_against_sql_injection(auth_client, seeded_db):
    sqli_payload = "' OR '1'='1'; DROP TABLE Product; --"
    for endpoint in ("/products/search", "/customers/search", "/suppliers/search"):
        resp = auth_client.get(endpoint, query_string={"query": sqli_payload})
        assert resp.status_code == 200
        assert resp.get_json() == []

    # Confirm tables remain intact after SQLi attempt
    assert auth_client.get("/api/product/1").status_code == 200
    assert auth_client.get("/api/customer/1").status_code == 200


def test_secret_key_is_never_hardcoded_default(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    app1 = create_app({"DATABASE_PATH": str(tmp_path / "a.db"), "TESTING": True})
    app2 = create_app({"DATABASE_PATH": str(tmp_path / "b.db"), "TESTING": True})
    assert app1.config["SECRET_KEY"] != "your_secret_key"
    assert app1.config["SECRET_KEY"] != app2.config["SECRET_KEY"]
    assert len(app1.config["SECRET_KEY"]) >= 32


def test_importing_app_module_does_not_mutate_production_db():
    prod_db = Path(__file__).resolve().parent.parent / "InventoryDB.db"
    mtime_before = prod_db.stat().st_mtime_ns
    importlib.reload(app_module)
    mtime_after = prod_db.stat().st_mtime_ns
    assert mtime_before == mtime_after


def test_api_transfer_does_not_leak_internal_sqlite_error(
    auth_client, app, monkeypatch
):
    def _boom(*_args, **_kwargs):
        raise sqlite3.OperationalError("SENSITIVE_INTERNAL_SCHEMA_DETAIL")

    monkeypatch.setattr(
        "inventory_app.routes_transactions.transfer_inventory", _boom
    )
    resp = auth_client.post(
        "/api/inventory/transfer",
        data={
            "product_id": "1",
            "from_location": "1",
            "to_location": "2",
            "quantity": "1",
        },
    )
    assert resp.status_code == 500
    body = resp.get_json()
    assert "SENSITIVE_INTERNAL_SCHEMA_DETAIL" not in body["error"]
    assert body["error"] == "Internal inventory transfer error"
