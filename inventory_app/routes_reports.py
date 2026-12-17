"""Dashboard, analytics reporting, and health check routes."""

from __future__ import annotations

from datetime import datetime
import json
import sqlite3

from flask import Flask, current_app, jsonify, render_template, request
from flask_login import login_required

from inventory_app.db import open_app_db
from inventory_app.services import build_inventory_summary, build_sales_report_charts


def health():
    try:
        with open_app_db() as conn:
            conn.execute("SELECT 1").fetchone()
        return jsonify({"status": "ok"}), 200
    except sqlite3.Error:
        current_app.logger.exception("Health check failed")
        return jsonify({"status": "unhealthy"}), 503


@login_required
def dashboard():
    with open_app_db() as conn:
        total_products = conn.execute("SELECT COUNT(*) FROM Product").fetchone()[0]
        total_customers = conn.execute(
            "SELECT COUNT(*) FROM Customer"
        ).fetchone()[0]
        sales_data = conn.execute(
            "SELECT COUNT(*), SUM(Total_Amount) FROM Sale WHERE Date = DATE('now')"
        ).fetchone()
        sales_today = sales_data[0] or 0
        sales_amount_today = sales_data[1] or 0
        low_stock = conn.execute(
            "SELECT COUNT(*) FROM Product WHERE Stock_Quantity < 10"
        ).fetchone()[0]
        recent_sales = conn.execute(
            """
            SELECT s.Sale_ID, c.Name, s.Date, s.Total_Amount, s.Amount_Paid
            FROM Sale s
            LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID
            ORDER BY s.Date DESC LIMIT 5
            """
        ).fetchall()
        sales_chart_rows = conn.execute(
            """
            SELECT Date, SUM(Total_Amount) AS Daily_Sales
            FROM Sale
            WHERE Date >= date('now', '-7 days')
            GROUP BY Date
            ORDER BY Date
            """
        ).fetchall()
        top_products = conn.execute(
            """
            SELECT p.Name, SUM(sd.Quantity) AS Total_Sold
            FROM Sale_Details sd
            JOIN Product p ON sd.Product_ID = p.Product_ID
            JOIN Sale s ON sd.Sale_ID = s.Sale_ID
            WHERE s.Date >= date('now', '-30 days')
            GROUP BY p.Product_ID
            ORDER BY Total_Sold DESC
            LIMIT 5
            """
        ).fetchall()

    chart_payload = json.dumps(
        {item["Date"]: item["Daily_Sales"] for item in sales_chart_rows}
    )
    return render_template(
        "dashboard.html",
        total_products=total_products,
        total_customers=total_customers,
        sales_today=sales_today,
        sales_amount_today=sales_amount_today,
        low_stock=low_stock,
        recent_sales=recent_sales,
        sales_chart_data=chart_payload,
        top_products=top_products,
    )


@login_required
def reports():
    return render_template("reports/index.html")


@login_required
def sales_report():
    start_date = request.form.get("start_date", datetime.now().strftime("%Y-%m-01"))
    end_date = request.form.get("end_date", datetime.now().strftime("%Y-%m-%d"))

    with open_app_db() as conn:
        daily_sales = conn.execute(
            """
            SELECT s.Date, COUNT(*) AS Sale_Count,
                   SUM(s.Total_Amount) AS Daily_Total
            FROM Sale s
            WHERE s.Date BETWEEN ? AND ?
            GROUP BY s.Date
            ORDER BY s.Date
            """,
            (start_date, end_date),
        ).fetchall()
        category_sales = conn.execute(
            """
            SELECT p.Category, SUM(sd.Quantity) AS Quantity_Sold,
                   SUM(sd.Quantity * sd.Price) AS Total_Sales
            FROM Sale_Details sd
            JOIN Product p ON sd.Product_ID = p.Product_ID
            JOIN Sale s ON sd.Sale_ID = s.Sale_ID
            WHERE s.Date BETWEEN ? AND ?
            GROUP BY p.Category
            ORDER BY Total_Sales DESC
            """,
            (start_date, end_date),
        ).fetchall()

    chart_data, category_chart_data = build_sales_report_charts(
        daily_sales, category_sales
    )
    return render_template(
        "reports/sales.html",
        start_date=start_date,
        end_date=end_date,
        daily_sales=daily_sales,
        category_sales=category_sales,
        chart_data=json.dumps(chart_data),
        category_chart_data=json.dumps(category_chart_data),
    )


@login_required
def inventory_report():
    with open_app_db() as conn:
        inventory = conn.execute(
            """
            SELECT p.Product_ID, p.Name, p.Category, p.Stock_Quantity,
                   p.General_Retail_Price, p.General_Wholesale_Price,
                   (p.Stock_Quantity * p.General_Retail_Price) AS Retail_Value,
                   (p.Stock_Quantity * p.General_Wholesale_Price) AS Cost_Value
            FROM Product p
            ORDER BY p.Category, p.Name
            """
        ).fetchall()
        location_summary = conn.execute(
            """
            SELECT l.Location_Name, SUM(pi.Quantity) AS Total_Items,
                   COUNT(DISTINCT pi.Product_ID) AS Unique_Products
            FROM Product_Inventory pi
            JOIN Inventory_Location l ON pi.Location_ID = l.Location_ID
            GROUP BY l.Location_ID
            ORDER BY l.Location_Name
            """
        ).fetchall()

    summary = build_inventory_summary(inventory, location_summary)
    return render_template(
        "reports/inventory.html",
        inventory=inventory,
        location_summary=location_summary,
        total_retail_value=summary["total_retail_value"],
        total_cost_value=summary["total_cost_value"],
        total_items=summary["total_items"],
        category_chart_data=json.dumps(summary["category_chart_data"]),
        location_chart_data=json.dumps(summary["location_chart_data"]),
    )


def register_report_routes(app: Flask) -> None:
    """Register dashboard, reporting, and operational health endpoints."""
    app.add_url_rule("/health", "health", health)
    app.add_url_rule("/dashboard", "dashboard", dashboard)
    app.add_url_rule("/reports", "reports", reports)
    app.add_url_rule(
        "/reports/sales", "sales_report", sales_report, methods=["GET", "POST"]
    )
    app.add_url_rule("/reports/inventory", "inventory_report", inventory_report)
