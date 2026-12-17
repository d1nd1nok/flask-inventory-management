"""Sales, purchase, stock transfer, and AJAX API routes."""

from __future__ import annotations

import sqlite3

from flask import (
    Flask,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import login_required

from inventory_app.db import open_app_db
from inventory_app.services import (
    InventoryError,
    ValidationError,
    extract_purchase_items,
    extract_sale_items,
    parse_non_negative_float,
    parse_positive_int,
    transfer_inventory,
)

WALKING_CUSTOMER_ID = 9999


def _ensure_walking_customer(conn: sqlite3.Connection) -> int:
    exists = conn.execute(
        "SELECT COUNT(*) FROM Customer WHERE Customer_ID = ?", (WALKING_CUSTOMER_ID,)
    ).fetchone()[0]
    if exists == 0:
        conn.execute(
            "INSERT INTO Customer (Customer_ID, Name, Type, Contact_Info) "
            "VALUES (?, 'Walking Customer', 'Retail', 'N/A')",
            (WALKING_CUSTOMER_ID,),
        )
    return WALKING_CUSTOMER_ID


def _upsert_location_inventory(
    conn: sqlite3.Connection, product_id: int, location_id: int, quantity: int
) -> None:
    exists = conn.execute(
        "SELECT COUNT(*) FROM Product_Inventory "
        "WHERE Product_ID = ? AND Location_ID = ?",
        (product_id, location_id),
    ).fetchone()[0]
    if exists > 0:
        conn.execute(
            "UPDATE Product_Inventory SET Quantity = Quantity + ? "
            "WHERE Product_ID = ? AND Location_ID = ?",
            (quantity, product_id, location_id),
        )
    else:
        conn.execute(
            "INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity) "
            "VALUES (?, ?, ?)",
            (product_id, location_id, quantity),
        )


def _resolve_supplier_id(conn: sqlite3.Connection, raw_supplier: str) -> int:
    if raw_supplier != "new":
        return parse_positive_int(raw_supplier, "supplier_id")
    supplier_name = request.form.get("supplier_name", "").strip()
    supplier_contact = request.form.get("supplier_contact", "").strip()
    if not supplier_name:
        raise ValidationError("New supplier name is required")
    cursor = conn.execute(
        "INSERT INTO Supplier (Name, Contact_No) VALUES (?, ?)",
        (supplier_name, supplier_contact),
    )
    return int(cursor.lastrowid)


@login_required
def sales():
    with open_app_db() as conn:
        rows = conn.execute(
            """
            SELECT s.*, c.Name AS Customer_Name
            FROM Sale s
            LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID
            ORDER BY s.Date DESC, s.Sale_ID DESC
            """
        ).fetchall()
    return render_template("sales/list.html", sales=rows)


@login_required
def new_sale():
    if request.method == "POST":
        try:
            raw_customer = request.form.get("customer_id", "")
            amount_paid = parse_non_negative_float(
                request.form.get("amount_paid", 0), "amount_paid"
            )
            items = extract_sale_items(request.form)
            if not items:
                raise ValidationError("At least one valid sale item is required")
        except ValidationError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("new_sale"))

        try:
            with open_app_db(commit=True) as conn:
                customer_id = (
                    _ensure_walking_customer(conn)
                    if raw_customer == "walking"
                    else parse_positive_int(raw_customer, "customer_id")
                )
                cursor = conn.execute(
                    "INSERT INTO Sale (Customer_ID, Date, Total_Amount, Amount_Paid) "
                    "VALUES (?, date('now'), 0, ?)",
                    (customer_id, amount_paid),
                )
                sale_id = cursor.lastrowid
                for item in items:
                    conn.execute(
                        "INSERT INTO Sale_Details "
                        "(Sale_ID, Product_ID, Quantity, Price) "
                        "VALUES (?, ?, ?, ?)",
                        (sale_id, item.product_id, item.quantity, item.price),
                    )
        except (ValidationError, sqlite3.IntegrityError) as exc:
            flash(f"Could not complete sale: {exc}", "danger")
            return redirect(url_for("new_sale"))

        flash("Sale completed successfully!", "success")
        return redirect(url_for("sales"))

    with open_app_db() as conn:
        products_list = conn.execute(
            "SELECT * FROM Product WHERE Stock_Quantity > 0 ORDER BY Name"
        ).fetchall()
        walking_exists = (
            conn.execute(
                "SELECT COUNT(*) FROM Customer WHERE Customer_ID = ?",
                (WALKING_CUSTOMER_ID,),
            ).fetchone()[0]
            > 0
        )
    return render_template(
        "sales/new.html", products=products_list, walking_exists=walking_exists
    )


@login_required
def sale_details(sale_id: int):
    with open_app_db() as conn:
        sale = conn.execute(
            """
            SELECT s.*, c.Name AS Customer_Name
            FROM Sale s
            LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID
            WHERE s.Sale_ID = ?
            """,
            (sale_id,),
        ).fetchone()
        if sale is None:
            flash("Sale not found", "danger")
            return redirect(url_for("sales"))
        details = conn.execute(
            """
            SELECT sd.*, p.Name AS Product_Name
            FROM Sale_Details sd
            JOIN Product p ON sd.Product_ID = p.Product_ID
            WHERE sd.Sale_ID = ?
            """,
            (sale_id,),
        ).fetchall()
    return render_template("sales/details.html", sale=sale, sale_details=details)


@login_required
def purchases():
    with open_app_db() as conn:
        rows = conn.execute(
            """
            SELECT p.*, s.Name AS Supplier_Name
            FROM Purchases p
            LEFT JOIN Supplier s ON p.Supplier_ID = s.Supplier_ID
            ORDER BY p.Date DESC, p.Purchase_ID DESC
            """
        ).fetchall()
    return render_template("purchases/list.html", purchases=rows)


@login_required
def new_purchase():
    if request.method == "POST":
        try:
            raw_supplier = request.form.get("supplier_id", "")
            items = extract_purchase_items(request.form)
            if not items:
                raise ValidationError("At least one valid purchase item is required")
        except ValidationError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("new_purchase"))

        try:
            with open_app_db(commit=True) as conn:
                supplier_id = _resolve_supplier_id(conn, raw_supplier)
                purchase_id = conn.execute(
                    "INSERT INTO Purchases (Supplier_ID, Date, Total_Amount) "
                    "VALUES (?, date('now'), 0)",
                    (supplier_id,),
                ).lastrowid
                for item in items:
                    conn.execute(
                        "INSERT INTO Purchase_Details "
                        "(Purchase_ID, Product_ID, Quantity, Price) "
                        "VALUES (?, ?, ?, ?)",
                        (purchase_id, item.product_id, item.quantity, item.price),
                    )
                    if item.location_id is not None:
                        _upsert_location_inventory(
                            conn, item.product_id, item.location_id, item.quantity
                        )
        except (ValidationError, sqlite3.IntegrityError) as exc:
            flash(f"Could not record purchase: {exc}", "danger")
            return redirect(url_for("new_purchase"))

        flash("Purchase recorded successfully!", "success")
        return redirect(url_for("purchases"))

    with open_app_db() as conn:
        products_list = conn.execute("SELECT * FROM Product ORDER BY Name").fetchall()
        suppliers_list = conn.execute("SELECT * FROM Supplier ORDER BY Name").fetchall()
        locations_list = conn.execute(
            "SELECT * FROM Inventory_Location ORDER BY Location_Name"
        ).fetchall()
    return render_template(
        "purchases/new.html",
        products=products_list,
        suppliers=suppliers_list,
        locations=locations_list,
    )


@login_required
def purchase_details(purchase_id: int):
    with open_app_db() as conn:
        purchase = conn.execute(
            """
            SELECT p.*, s.Name AS Supplier_Name
            FROM Purchases p
            LEFT JOIN Supplier s ON p.Supplier_ID = s.Supplier_ID
            WHERE p.Purchase_ID = ?
            """,
            (purchase_id,),
        ).fetchone()
        if purchase is None:
            flash("Purchase not found", "danger")
            return redirect(url_for("purchases"))
        details = conn.execute(
            """
            SELECT pd.*, p.Name AS Product_Name
            FROM Purchase_Details pd
            JOIN Product p ON pd.Product_ID = p.Product_ID
            WHERE pd.Purchase_ID = ?
            """,
            (purchase_id,),
        ).fetchall()
    return render_template(
        "purchases/details.html", purchase=purchase, purchase_details=details
    )


@login_required
def api_product(product_id: int):
    with open_app_db() as conn:
        product = conn.execute(
            "SELECT * FROM Product WHERE Product_ID = ?", (product_id,)
        ).fetchone()
    if product:
        return jsonify(dict(product))
    return jsonify({"error": "Product not found"}), 404


@login_required
def api_customer(customer_id: int):
    with open_app_db() as conn:
        customer = conn.execute(
            "SELECT * FROM Customer WHERE Customer_ID = ?", (customer_id,)
        ).fetchone()
    if customer:
        return jsonify(dict(customer))
    return jsonify({"error": "Customer not found"}), 404


@login_required
def api_inventory_transfer():
    try:
        with open_app_db() as conn:
            transfer_inventory(
                conn,
                product_id=request.form.get("product_id"),
                from_location=request.form.get("from_location"),
                to_location=request.form.get("to_location"),
                quantity=request.form.get("quantity"),
            )
        return jsonify(
            {"success": True, "message": "Inventory transferred successfully"}
        )
    except (ValidationError, InventoryError) as exc:
        return jsonify({"error": str(exc)}), 400
    except sqlite3.Error:
        current_app.logger.exception("Database error during API inventory transfer")
        return jsonify({"error": "Internal inventory transfer error"}), 500


@login_required
def inventory_transfer():
    if request.method == "POST":
        try:
            with open_app_db() as conn:
                transfer_inventory(
                    conn,
                    product_id=request.form.get("product_id"),
                    from_location=request.form.get("from_location"),
                    to_location=request.form.get("to_location"),
                    quantity=request.form.get("quantity"),
                )
            flash("Inventory transferred successfully", "success")
        except (ValidationError, InventoryError) as exc:
            flash(str(exc), "danger")
        except sqlite3.Error:
            current_app.logger.exception("Database error during inventory transfer")
            flash("Internal error during inventory transfer", "danger")
        return redirect(url_for("inventory_transfer"))

    with open_app_db() as conn:
        products_list = conn.execute("SELECT * FROM Product ORDER BY Name").fetchall()
        locations_list = conn.execute(
            "SELECT * FROM Inventory_Location ORDER BY Location_Name"
        ).fetchall()
        inventory_rows = conn.execute(
            """
            SELECT pi.Product_ID, pi.Location_ID, pi.Quantity,
                   p.Name AS Product_Name, l.Location_Name
            FROM Product_Inventory pi
            JOIN Product p ON pi.Product_ID = p.Product_ID
            JOIN Inventory_Location l ON pi.Location_ID = l.Location_ID
            ORDER BY p.Name, l.Location_Name
            """
        ).fetchall()
    return render_template(
        "inventory/transfer.html",
        products=products_list,
        locations=locations_list,
        inventory=inventory_rows,
    )


def register_transaction_routes(app: Flask) -> None:
    """Register sales, purchases, transfers, and AJAX API routes."""
    app.add_url_rule("/sales", "sales", sales)
    app.add_url_rule("/sales/new", "new_sale", new_sale, methods=["GET", "POST"])
    app.add_url_rule("/sales/details/<int:sale_id>", "sale_details", sale_details)
    app.add_url_rule("/purchases", "purchases", purchases)
    app.add_url_rule(
        "/purchases/new", "new_purchase", new_purchase, methods=["GET", "POST"]
    )
    app.add_url_rule(
        "/purchases/details/<int:purchase_id>", "purchase_details", purchase_details
    )
    app.add_url_rule("/api/product/<int:product_id>", "api_product", api_product)
    app.add_url_rule("/api/customer/<int:customer_id>", "api_customer", api_customer)
    app.add_url_rule(
        "/api/inventory/transfer",
        "api_inventory_transfer",
        api_inventory_transfer,
        methods=["POST"],
    )
    app.add_url_rule(
        "/inventory/transfer",
        "inventory_transfer",
        inventory_transfer,
        methods=["GET", "POST"],
    )
