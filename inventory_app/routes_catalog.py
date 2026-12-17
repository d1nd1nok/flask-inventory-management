"""Catalog, entity, employee, and category routes preserving legacy endpoints."""

from __future__ import annotations

from datetime import datetime

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required

from inventory_app.db import open_app_db
from inventory_app.services import (
    ValidationError,
    parse_non_negative_float,
    parse_non_negative_int,
)


@login_required
def customers():
    with open_app_db() as conn:
        rows = conn.execute("SELECT * FROM Customer ORDER BY Customer_ID").fetchall()
    return render_template("customers/list.html", customers=rows)


@login_required
def add_customer():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        customer_type = request.form.get("type", "").strip()
        contact_info = request.form.get("contact_info", "").strip()
        if not name or customer_type not in ("Retail", "Wholesale"):
            flash("Valid customer name and type are required", "danger")
            return redirect(url_for("add_customer"))

        with open_app_db(commit=True) as conn:
            cursor = conn.execute(
                "INSERT INTO Customer (Name, Type, Contact_Info) VALUES (?, ?, ?)",
                (name, customer_type, contact_info),
            )
            customer_id = cursor.lastrowid
        flash(f"Customer added successfully with ID: {customer_id}", "success")
        return redirect(url_for("customers"))

    return render_template("customers/add.html")


@login_required
def search_customer():
    query = request.args.get("query", "")
    pattern = f"%{query}%"
    with open_app_db() as conn:
        rows = conn.execute(
            "SELECT * FROM Customer "
            "WHERE Customer_ID LIKE ? OR Name LIKE ? OR Contact_Info LIKE ?",
            (pattern, pattern, pattern),
        ).fetchall()
    return jsonify([dict(customer) for customer in rows])


@login_required
def edit_customer(customer_id: int):
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        customer_type = request.form.get("type", "").strip()
        contact_info = request.form.get("contact_info", "").strip()
        if not name or customer_type not in ("Retail", "Wholesale"):
            flash("Valid customer name and type are required", "danger")
            return redirect(url_for("edit_customer", customer_id=customer_id))

        with open_app_db(commit=True) as conn:
            conn.execute(
                "UPDATE Customer SET Name = ?, Type = ?, Contact_Info = ? "
                "WHERE Customer_ID = ?",
                (name, customer_type, contact_info, customer_id),
            )
        flash("Customer updated successfully", "success")
        return redirect(url_for("customers"))

    with open_app_db() as conn:
        customer = conn.execute(
            "SELECT * FROM Customer WHERE Customer_ID = ?", (customer_id,)
        ).fetchone()

    if customer is None:
        flash("Customer not found", "danger")
        return redirect(url_for("customers"))
    return render_template("customers/edit.html", customer=customer)


@login_required
def products():
    with open_app_db() as conn:
        rows = conn.execute(
            """
            SELECT p.*,
                   (SELECT SUM(pi.Quantity) FROM Product_Inventory pi
                    WHERE pi.Product_ID = p.Product_ID) AS Total_Inventory
            FROM Product p
            ORDER BY p.Product_ID
            """
        ).fetchall()
    return render_template("products/list.html", products=rows)


@login_required
def add_product():
    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            category = request.form.get("category", "").strip()
            retail = parse_non_negative_float(
                request.form.get("retail_price"), "retail_price"
            )
            wholesale = parse_non_negative_float(
                request.form.get("wholesale_price"), "wholesale_price"
            )
            stock = parse_non_negative_int(
                request.form.get("stock_quantity"), "stock_quantity"
            )
            if not name:
                raise ValidationError("Product name is required")
        except (KeyError, ValidationError) as exc:
            flash(str(exc), "danger")
            return redirect(url_for("add_product"))

        with open_app_db(commit=True) as conn:
            cursor = conn.execute(
                "INSERT INTO Product "
                "(Name, Category, General_Retail_Price, "
                "General_Wholesale_Price, Stock_Quantity) "
                "VALUES (?, ?, ?, ?, ?)",
                (name, category, retail, wholesale, stock),
            )
            product_id = cursor.lastrowid
        flash(f"Product added successfully with ID: {product_id}", "success")
        return redirect(url_for("products"))

    with open_app_db() as conn:
        rows = conn.execute(
            "SELECT DISTINCT Category FROM Product WHERE Category IS NOT NULL"
        ).fetchall()
    categories_list = [row["Category"] for row in rows]
    return render_template("products/add.html", categories=categories_list)


@login_required
def edit_product(product_id: int):
    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            category = request.form.get("category", "").strip()
            retail = parse_non_negative_float(
                request.form.get("retail_price"), "retail_price"
            )
            wholesale = parse_non_negative_float(
                request.form.get("wholesale_price"), "wholesale_price"
            )
            if not name:
                raise ValidationError("Product name is required")
        except (KeyError, ValidationError) as exc:
            flash(str(exc), "danger")
            return redirect(url_for("edit_product", product_id=product_id))

        with open_app_db(commit=True) as conn:
            conn.execute(
                "UPDATE Product SET Name = ?, Category = ?, "
                "General_Retail_Price = ?, General_Wholesale_Price = ? "
                "WHERE Product_ID = ?",
                (name, category, retail, wholesale, product_id),
            )
        flash("Product updated successfully", "success")
        return redirect(url_for("products"))

    with open_app_db() as conn:
        product = conn.execute(
            "SELECT * FROM Product WHERE Product_ID = ?", (product_id,)
        ).fetchone()
        cat_rows = conn.execute(
            "SELECT DISTINCT Category FROM Product "
            "WHERE Category IS NOT NULL AND Category != ''"
        ).fetchall()

    if product is None:
        flash("Product not found", "danger")
        return redirect(url_for("products"))
    categories_list = [row["Category"] for row in cat_rows]
    return render_template(
        "products/edit.html", product=product, categories=categories_list
    )


@login_required
def search_product():
    query = request.args.get("query", "")
    pattern = f"%{query}%"
    with open_app_db() as conn:
        rows = conn.execute(
            """
            SELECT p.*,
                   (SELECT SUM(pi.Quantity) FROM Product_Inventory pi
                    WHERE pi.Product_ID = p.Product_ID) AS Total_Inventory
            FROM Product p
            WHERE p.Product_ID LIKE ? OR p.Name LIKE ? OR p.Category LIKE ?
            ORDER BY p.Product_ID
            """,
            (pattern, pattern, pattern),
        ).fetchall()
    return jsonify([dict(product) for product in rows])


@login_required
def suppliers():
    with open_app_db() as conn:
        rows = conn.execute("SELECT * FROM Supplier ORDER BY Supplier_ID").fetchall()
    return render_template("suppliers/list.html", suppliers=rows)


@login_required
def add_supplier():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        contact_no = request.form.get("contact_no", "").strip()
        if not name:
            flash("Supplier name is required", "danger")
            return redirect(url_for("add_supplier"))

        with open_app_db(commit=True) as conn:
            cursor = conn.execute(
                "INSERT INTO Supplier (Name, Contact_No) VALUES (?, ?)",
                (name, contact_no),
            )
            supplier_id = cursor.lastrowid
        flash(f"Supplier added successfully with ID: {supplier_id}", "success")
        return redirect(url_for("suppliers"))

    return render_template("suppliers/add.html")


@login_required
def search_supplier():
    query = request.args.get("query", "")
    pattern = f"%{query}%"
    with open_app_db() as conn:
        rows = conn.execute(
            "SELECT * FROM Supplier "
            "WHERE Supplier_ID LIKE ? OR Name LIKE ? OR Contact_No LIKE ?",
            (pattern, pattern, pattern),
        ).fetchall()
    return jsonify([dict(supplier) for supplier in rows])


@login_required
def locations():
    with open_app_db() as conn:
        rows = conn.execute(
            "SELECT * FROM Inventory_Location ORDER BY Location_ID"
        ).fetchall()
    return render_template("locations/list.html", locations=rows)


@login_required
def add_location():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Location name is required", "danger")
            return redirect(url_for("add_location"))

        with open_app_db(commit=True) as conn:
            cursor = conn.execute(
                "INSERT INTO Inventory_Location (Location_Name) VALUES (?)",
                (name,),
            )
            location_id = cursor.lastrowid
        flash(f"Location added successfully with ID: {location_id}", "success")
        return redirect(url_for("locations"))

    return render_template("locations/add.html")


@login_required
def employees():
    with open_app_db() as conn:
        rows = conn.execute("SELECT * FROM Employees ORDER BY Employee_ID").fetchall()
    return render_template("employees/list.html", employees=rows)


@login_required
def add_employee():
    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            contact = request.form.get("contact", "").strip()
            salary = parse_non_negative_float(request.form.get("salary"), "salary")
            if not name:
                raise ValidationError("Employee name is required")
        except (KeyError, ValidationError) as exc:
            flash(str(exc), "danger")
            return redirect(url_for("add_employee"))

        with open_app_db(commit=True) as conn:
            cursor = conn.execute(
                "INSERT INTO Employees (Name, Contact, Monthly_Salary) "
                "VALUES (?, ?, ?)",
                (name, contact, salary),
            )
            employee_id = cursor.lastrowid
        flash(f"Employee added successfully with ID: {employee_id}", "success")
        return redirect(url_for("employees"))

    return render_template("employees/add.html")


@login_required
def employee_salary():
    if request.method == "POST":
        try:
            employee_id = parse_non_negative_int(
                request.form.get("employee_id"), "employee_id"
            )
            amount = parse_non_negative_float(request.form.get("amount"), "amount")
        except ValidationError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("employee_salary"))

        payment_date = request.form.get("date") or datetime.now().strftime("%Y-%m-%d")
        with open_app_db(commit=True) as conn:
            conn.execute(
                "INSERT INTO Employee_Salary_Payment "
                "(Employee_ID, Date, Amount_Paid) VALUES (?, ?, ?)",
                (employee_id, payment_date, amount),
            )
        flash("Salary payment recorded successfully", "success")
        return redirect(url_for("employee_salary"))

    with open_app_db() as conn:
        staff = conn.execute("SELECT * FROM Employees ORDER BY Name").fetchall()
        payments = conn.execute(
            """
            SELECT esp.*, e.Name AS Employee_Name
            FROM Employee_Salary_Payment esp
            JOIN Employees e ON esp.Employee_ID = e.Employee_ID
            ORDER BY esp.Date DESC
            """
        ).fetchall()
    return render_template(
        "employees/salary.html",
        employees=staff,
        payments=payments,
        datetime=datetime,
    )


@login_required
def categories():
    with open_app_db() as conn:
        rows = conn.execute(
            """
            SELECT Category, COUNT(*) AS Product_Count
            FROM Product
            WHERE Category IS NOT NULL AND Category != ''
            GROUP BY Category
            ORDER BY Category
            """
        ).fetchall()
    return render_template("categories/list.html", categories=rows)


@login_required
def add_category():
    if request.method == "POST":
        category = (request.form.get("category") or "").strip()
        if category:
            with open_app_db(commit=True) as conn:
                exists = conn.execute(
                    "SELECT COUNT(*) FROM Product WHERE Category = ?", (category,)
                ).fetchone()[0]
                if exists == 0:
                    conn.execute(
                        "INSERT INTO Product "
                        "(Name, Category, General_Retail_Price, "
                        "General_Wholesale_Price, Stock_Quantity) "
                        "VALUES (?, ?, 0, 0, 0)",
                        (f"{category} - Category", category),
                    )
                    flash(f'Category "{category}" added successfully', "success")
                else:
                    flash(f'Category "{category}" already exists', "warning")
        return redirect(url_for("categories"))

    return render_template("categories/add.html")


def register_catalog_routes(app: Flask) -> None:
    """Register CRUD routes preserving legacy endpoint names."""
    app.add_url_rule("/customers", "customers", customers)
    app.add_url_rule(
        "/customers/add", "add_customer", add_customer, methods=["GET", "POST"]
    )
    app.add_url_rule(
        "/customers/search", "search_customer", search_customer, methods=["GET"]
    )
    app.add_url_rule(
        "/customers/edit/<int:customer_id>",
        "edit_customer",
        edit_customer,
        methods=["GET", "POST"],
    )
    app.add_url_rule("/products", "products", products)
    app.add_url_rule(
        "/products/add", "add_product", add_product, methods=["GET", "POST"]
    )
    app.add_url_rule(
        "/products/edit/<int:product_id>",
        "edit_product",
        edit_product,
        methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/products/search", "search_product", search_product, methods=["GET"]
    )
    app.add_url_rule("/suppliers", "suppliers", suppliers)
    app.add_url_rule(
        "/suppliers/add", "add_supplier", add_supplier, methods=["GET", "POST"]
    )
    app.add_url_rule(
        "/suppliers/search", "search_supplier", search_supplier, methods=["GET"]
    )
    app.add_url_rule("/locations", "locations", locations)
    app.add_url_rule(
        "/locations/add", "add_location", add_location, methods=["GET", "POST"]
    )
    app.add_url_rule("/employees", "employees", employees)
    app.add_url_rule(
        "/employees/add", "add_employee", add_employee, methods=["GET", "POST"]
    )
    app.add_url_rule(
        "/employees/salary", "employee_salary", employee_salary, methods=["GET", "POST"]
    )
    app.add_url_rule("/categories", "categories", categories)
    app.add_url_rule(
        "/categories/add", "add_category", add_category, methods=["GET", "POST"]
    )
