"""End-to-end HTTP regression tests for sales, purchases, transfers, API, reports."""

from __future__ import annotations

from inventory_app.db import db_session


class TestSalesWorkflow:
    def test_new_sale_walking_customer_updates_stock_and_details(
        self, auth_client, seeded_db
    ):
        assert auth_client.get("/sales").status_code == 200
        assert auth_client.get("/sales/new").status_code == 200

        resp = auth_client.post(
            "/sales/new",
            data={
                "customer_id": "walking",
                "amount_paid": "2400",
                "product_id[0]": "1",
                "quantity[0]": "2",
                "price[0]": "1200",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Sale completed successfully!" in resp.data

        with db_session(seeded_db) as conn:
            stock = conn.execute(
                "SELECT Stock_Quantity FROM Product WHERE Product_ID = 1"
            ).fetchone()[0]
            sale = conn.execute(
                "SELECT Sale_ID, Customer_ID, Total_Amount FROM Sale"
            ).fetchone()
        assert stock == 18
        assert sale["Customer_ID"] == 9999
        assert sale["Total_Amount"] == 2400.0

        details = auth_client.get(f"/sales/details/{sale['Sale_ID']}")
        assert details.status_code == 200
        assert b"Laptop Pro" in details.data

    def test_sale_validation_and_missing_details(self, auth_client, seeded_db):
        empty = auth_client.post(
            "/sales/new",
            data={"customer_id": "1", "amount_paid": "0"},
            follow_redirects=True,
        )
        assert b"At least one valid sale item is required" in empty.data

        oversell = auth_client.post(
            "/sales/new",
            data={
                "customer_id": "1",
                "amount_paid": "0",
                "product_id[0]": "2",
                "quantity[0]": "500",
                "price[0]": "15",
            },
            follow_redirects=True,
        )
        assert b"Could not complete sale" in oversell.data

        missing = auth_client.get("/sales/details/9999", follow_redirects=True)
        assert b"Sale not found" in missing.data


class TestPurchaseWorkflow:
    def test_new_purchase_with_indexed_js_keys_and_new_supplier(
        self, auth_client, seeded_db
    ):
        """Regression test verifying indexed purchase form keys persist items."""
        assert auth_client.get("/purchases").status_code == 200
        assert auth_client.get("/purchases/new").status_code == 200

        resp = auth_client.post(
            "/purchases/new",
            data={
                "supplier_id": "new",
                "supplier_name": "KazElectro",
                "supplier_contact": "+7-777-888-9900",
                "product_id[0]": "2",
                "quantity[0]": "10",
                "price[0]": "7.5",
                "location_id[0]": "1",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Purchase recorded successfully!" in resp.data

        with db_session(seeded_db) as conn:
            stock = conn.execute(
                "SELECT Stock_Quantity FROM Product WHERE Product_ID = 2"
            ).fetchone()[0]
            loc_qty = conn.execute(
                "SELECT Quantity FROM Product_Inventory "
                "WHERE Product_ID = 2 AND Location_ID = 1"
            ).fetchone()[0]
            purchase = conn.execute(
                "SELECT Purchase_ID, Total_Amount FROM Purchases"
            ).fetchone()
        assert stock == 15
        assert loc_qty == 15
        assert purchase["Total_Amount"] == 75.0

        det = auth_client.get(f"/purchases/details/{purchase['Purchase_ID']}")
        assert det.status_code == 200
        assert b"USB-C Cable" in det.data

    def test_new_purchase_existing_supplier_creates_new_location_inventory(
        self, auth_client, seeded_db
    ):
        resp = auth_client.post(
            "/purchases/new",
            data={
                "supplier_id": "1",
                "product_id[]": "2",
                "quantity[]": "4",
                "price[]": "8.0",
                "location_id[]": "2",
            },
            follow_redirects=True,
        )
        assert b"Purchase recorded successfully!" in resp.data

        with db_session(seeded_db) as conn:
            loc_qty = conn.execute(
                "SELECT Quantity FROM Product_Inventory "
                "WHERE Product_ID = 2 AND Location_ID = 2"
            ).fetchone()[0]
        assert loc_qty == 4

    def test_purchase_validation_and_not_found(self, auth_client, seeded_db):
        empty = auth_client.post(
            "/purchases/new", data={"supplier_id": "1"}, follow_redirects=True
        )
        assert b"At least one valid purchase item is required" in empty.data

        no_name = auth_client.post(
            "/purchases/new",
            data={
                "supplier_id": "new",
                "supplier_name": "",
                "product_id[0]": "1",
                "quantity[0]": "1",
                "price[0]": "100",
            },
            follow_redirects=True,
        )
        assert b"New supplier name is required" in no_name.data

        missing = auth_client.get("/purchases/details/9999", follow_redirects=True)
        assert b"Purchase not found" in missing.data


class TestTransferAndAjaxEndpoints:
    def test_api_product_and_customer(self, auth_client, seeded_db):
        p_ok = auth_client.get("/api/product/1")
        assert p_ok.status_code == 200
        assert p_ok.get_json()["Name"] == "Laptop Pro"
        assert auth_client.get("/api/product/999").status_code == 404

        c_ok = auth_client.get("/api/customer/1")
        assert c_ok.status_code == 200
        assert c_ok.get_json()["Name"] == "Acme Retail"
        assert auth_client.get("/api/customer/999").status_code == 404

    def test_api_inventory_transfer_success_and_errors(self, auth_client, seeded_db):
        ok = auth_client.post(
            "/api/inventory/transfer",
            data={
                "product_id": "1",
                "from_location": "1",
                "to_location": "2",
                "quantity": "5",
            },
        )
        assert ok.status_code == 200
        assert ok.get_json()["success"] is True

        low = auth_client.post(
            "/api/inventory/transfer",
            data={
                "product_id": "1",
                "from_location": "1",
                "to_location": "2",
                "quantity": "999",
            },
        )
        assert low.status_code == 400
        assert "Not enough inventory" in low.get_json()["error"]

        neg = auth_client.post(
            "/api/inventory/transfer",
            data={
                "product_id": "1",
                "from_location": "1",
                "to_location": "2",
                "quantity": "-3",
            },
        )
        assert neg.status_code == 400

    def test_web_inventory_transfer_page_and_post(self, auth_client, seeded_db):
        assert auth_client.get("/inventory/transfer").status_code == 200
        ok = auth_client.post(
            "/inventory/transfer",
            data={
                "product_id": "1",
                "from_location": "1",
                "to_location": "2",
                "quantity": "2",
            },
            follow_redirects=True,
        )
        assert b"Inventory transferred successfully" in ok.data

        err = auth_client.post(
            "/inventory/transfer",
            data={
                "product_id": "1",
                "from_location": "1",
                "to_location": "1",
                "quantity": "2",
            },
            follow_redirects=True,
        )
        assert b"must be different" in err.data


class TestReportsDashboardAndHealth:
    def test_dashboard_and_reports_render(self, auth_client, seeded_db):
        assert auth_client.get("/dashboard").status_code == 200
        assert auth_client.get("/reports").status_code == 200
        assert auth_client.get("/reports/sales").status_code == 200
        post_sales = auth_client.post(
            "/reports/sales",
            data={"start_date": "2020-01-01", "end_date": "2030-12-31"},
        )
        assert post_sales.status_code == 200
        assert auth_client.get("/reports/inventory").status_code == 200

    def test_health_endpoint_ok_and_degraded(self, app, client):
        ok = client.get("/health")
        assert ok.status_code == 200
        assert ok.get_json()["status"] == "ok"

        app.config["DATABASE_PATH"] = "/nonexistent/readonly/path/broken.db"
        bad = client.get("/health")
        assert bad.status_code == 503
        assert bad.get_json()["status"] == "unhealthy"
