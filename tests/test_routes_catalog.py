"""HTTP characterization & regression tests for auth and catalog CRUD routes."""

from __future__ import annotations

from tests.conftest import TEST_ADMIN_CRED, TEST_ADMIN_USER


class TestAuthentication:
    def test_login_page_renders(self, client):
        resp = client.get("/login")
        assert resp.status_code == 200

    def test_invalid_login_shows_error(self, client):
        resp = client.post(
            "/login",
            data={"username": TEST_ADMIN_USER, "password": "wrong"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Invalid username or password" in resp.data

    def test_index_redirects_to_dashboard_when_authenticated(self, auth_client):
        resp = auth_client.get("/", follow_redirects=False)
        assert resp.status_code == 302
        assert "/dashboard" in resp.headers["Location"]

    def test_logout_clears_session(self, auth_client):
        resp = auth_client.get("/logout", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]
        after = auth_client.get("/dashboard", follow_redirects=False)
        assert after.status_code == 302
        assert "/login" in after.headers["Location"]

    def test_valid_login_succeeds(self, client):
        resp = client.post(
            "/login",
            data={"username": TEST_ADMIN_USER, "password": TEST_ADMIN_CRED},
            follow_redirects=True,
        )
        assert resp.status_code == 200


class TestCustomerRoutes:
    def test_add_list_search_edit_customer(self, auth_client):
        assert auth_client.get("/customers/add").status_code == 200
        resp = auth_client.post(
            "/customers/add",
            data={
                "name": "Nurlan Store",
                "type": "Retail",
                "contact_info": "+7-707-123-4567",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Nurlan Store" in resp.data

        search = auth_client.get("/customers/search?query=Nurlan")
        assert search.status_code == 200
        payload = search.get_json()
        assert len(payload) == 1
        cid = payload[0]["Customer_ID"]

        assert auth_client.get(f"/customers/edit/{cid}").status_code == 200
        upd = auth_client.post(
            f"/customers/edit/{cid}",
            data={
                "name": "Nurlan Wholesale",
                "type": "Wholesale",
                "contact_info": "+7-707-999-0000",
            },
            follow_redirects=True,
        )
        assert upd.status_code == 200
        assert b"Nurlan Wholesale" in upd.data

    def test_customer_validation_and_not_found(self, auth_client):
        bad = auth_client.post(
            "/customers/add",
            data={"name": "", "type": "InvalidType", "contact_info": ""},
            follow_redirects=True,
        )
        assert b"Valid customer name and type are required" in bad.data

        bad_edit = auth_client.post(
            "/customers/edit/1",
            data={"name": "", "type": "InvalidType", "contact_info": ""},
            follow_redirects=True,
        )
        assert b"Valid customer name and type are required" in bad_edit.data

        missing = auth_client.get("/customers/edit/9999", follow_redirects=True)
        assert b"Customer not found" in missing.data


class TestProductRoutes:
    def test_add_list_search_edit_product(self, auth_client):
        assert auth_client.get("/products/add").status_code == 200
        resp = auth_client.post(
            "/products/add",
            data={
                "name": "Mechanical Keyboard",
                "category": "Peripherals",
                "retail_price": "99.99",
                "wholesale_price": "70.00",
                "stock_quantity": "25",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Mechanical Keyboard" in resp.data

        search = auth_client.get("/products/search?query=Keyboard")
        assert search.status_code == 200
        items = search.get_json()
        assert len(items) == 1
        pid = items[0]["Product_ID"]

        assert auth_client.get(f"/products/edit/{pid}").status_code == 200
        edit = auth_client.post(
            f"/products/edit/{pid}",
            data={
                "name": "Mechanical Keyboard Pro",
                "category": "Peripherals",
                "retail_price": "119.99",
                "wholesale_price": "80.00",
            },
            follow_redirects=True,
        )
        assert edit.status_code == 200
        assert b"Mechanical Keyboard Pro" in edit.data

    def test_product_validation_and_not_found(self, auth_client):
        bad_add = auth_client.post(
            "/products/add",
            data={
                "name": "Bad Item",
                "category": "Test",
                "retail_price": "-10",
                "wholesale_price": "5",
                "stock_quantity": "1",
            },
            follow_redirects=True,
        )
        assert b"cannot be negative" in bad_add.data

        bad_edit = auth_client.post(
            "/products/edit/1",
            data={
                "name": "",
                "category": "Test",
                "retail_price": "10",
                "wholesale_price": "5",
            },
            follow_redirects=True,
        )
        assert b"Product name is required" in bad_edit.data

        missing = auth_client.get("/products/edit/9999", follow_redirects=True)
        assert b"Product not found" in missing.data


class TestSuppliersLocationsEmployeesCategories:
    def test_suppliers_crud_and_search(self, auth_client):
        assert auth_client.get("/suppliers").status_code == 200
        assert auth_client.get("/suppliers/add").status_code == 200
        empty = auth_client.post(
            "/suppliers/add",
            data={"name": "", "contact_no": "123"},
            follow_redirects=True,
        )
        assert b"Supplier name is required" in empty.data

        ok = auth_client.post(
            "/suppliers/add",
            data={"name": "SilkRoad Logistics", "contact_no": "+7-727-111"},
            follow_redirects=True,
        )
        assert b"SilkRoad Logistics" in ok.data

        res = auth_client.get("/suppliers/search?query=SilkRoad")
        assert len(res.get_json()) == 1

    def test_locations_crud(self, auth_client):
        assert auth_client.get("/locations").status_code == 200
        assert auth_client.get("/locations/add").status_code == 200
        bad = auth_client.post(
            "/locations/add", data={"name": ""}, follow_redirects=True
        )
        assert b"Location name is required" in bad.data

        ok = auth_client.post(
            "/locations/add", data={"name": "Almaty Hub"}, follow_redirects=True
        )
        assert b"Almaty Hub" in ok.data

    def test_employees_and_salary_payments(self, auth_client, seeded_db):
        assert auth_client.get("/employees").status_code == 200
        assert auth_client.get("/employees/add").status_code == 200
        bad_emp = auth_client.post(
            "/employees/add",
            data={"name": "John", "contact": "123", "salary": "-100"},
            follow_redirects=True,
        )
        assert b"cannot be negative" in bad_emp.data

        ok_emp = auth_client.post(
            "/employees/add",
            data={"name": "Timur", "contact": "+7-700", "salary": "4000"},
            follow_redirects=True,
        )
        assert b"Timur" in ok_emp.data

        assert auth_client.get("/employees/salary").status_code == 200
        bad_pay = auth_client.post(
            "/employees/salary",
            data={"employee_id": "1", "amount": "-50", "date": "2026-12-17"},
            follow_redirects=True,
        )
        assert b"cannot be negative" in bad_pay.data

        ok_pay = auth_client.post(
            "/employees/salary",
            data={"employee_id": "1", "amount": "3500", "date": "2026-12-17"},
            follow_redirects=True,
        )
        assert b"Salary payment recorded successfully" in ok_pay.data

    def test_categories_add_and_duplicate(self, auth_client):
        assert auth_client.get("/categories").status_code == 200
        assert auth_client.get("/categories/add").status_code == 200
        first = auth_client.post(
            "/categories/add", data={"category": "Networking"}, follow_redirects=True
        )
        assert b"added successfully" in first.data
        dup = auth_client.post(
            "/categories/add", data={"category": "Networking"}, follow_redirects=True
        )
        assert b"already exists" in dup.data
