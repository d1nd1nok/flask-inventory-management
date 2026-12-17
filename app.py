"""Flask Application Factory entry point for the Inventory Management System."""

from __future__ import annotations

from collections.abc import Mapping
import os
from pathlib import Path
import secrets
from typing import Any

from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, UserMixin, login_required, login_user, logout_user
from werkzeug.security import check_password_hash

from inventory_app.db import DEFAULT_SCHEMA_PATH, init_database, open_app_db
from inventory_app.routes_catalog import register_catalog_routes
from inventory_app.routes_reports import register_report_routes
from inventory_app.routes_transactions import register_transaction_routes

BASE_DIR = Path(__file__).resolve().parent


class User(UserMixin):
    """Admin user model for Flask-Login authentication."""

    def __init__(self, user_id: int, username: str, password_hash: str) -> None:
        self.id = user_id
        self.username = username
        self.password_hash = password_hash


def _load_user(user_id: str) -> User | None:
    with open_app_db() as conn:
        user_data = conn.execute(
            "SELECT * FROM admin_users WHERE id = ?", (user_id,)
        ).fetchone()
    if user_data:
        return User(user_data["id"], user_data["username"], user_data["password_hash"])
    return None


def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        with open_app_db() as conn:
            user_data = conn.execute(
                "SELECT * FROM admin_users WHERE username = ?", (username,)
            ).fetchone()
        if user_data and check_password_hash(user_data["password_hash"], password):
            user = User(
                user_data["id"], user_data["username"], user_data["password_hash"]
            )
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Invalid username or password", "danger")
    return render_template("login.html")


@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


@login_required
def index():
    return redirect(url_for("dashboard"))


def create_app(test_config: Mapping[str, Any] | None = None) -> Flask:
    """Create and configure a Flask application without global side effects."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )

    enable_fk_env = os.environ.get("ENABLE_FOREIGN_KEYS", "1") == "1"
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_PATH=os.environ.get("DATABASE_PATH", str(BASE_DIR / "InventoryDB.db")),
        SCHEMA_PATH=str(DEFAULT_SCHEMA_PATH),
        ENABLE_FOREIGN_KEYS=enable_fk_env,
        INIT_DB_ON_STARTUP=True,
        ADMIN_DEFAULT_USERNAME=os.environ.get("ADMIN_DEFAULT_USERNAME", "admin"),
        ADMIN_DEFAULT_SECRET=os.environ.get("ADMIN_DEFAULT_PASSWORD"),
    )
    if test_config:
        app.config.update(test_config)

    if app.config["INIT_DB_ON_STARTUP"]:
        init_database(
            app.config["DATABASE_PATH"],
            schema_path=app.config["SCHEMA_PATH"],
            default_admin_username=app.config["ADMIN_DEFAULT_USERNAME"],
            default_admin_secret=app.config["ADMIN_DEFAULT_SECRET"],
            enable_foreign_keys=app.config["ENABLE_FOREIGN_KEYS"],
        )

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = "login"
    login_manager.user_loader(_load_user)

    app.add_url_rule("/login", "login", login, methods=["GET", "POST"])
    app.add_url_rule("/logout", "logout", logout)
    app.add_url_rule("/", "index", index)

    register_catalog_routes(app)
    register_transaction_routes(app)
    register_report_routes(app)

    return app


if __name__ == "__main__":
    debug_enabled = os.environ.get("FLASK_DEBUG", "0") == "1"
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    create_app().run(host=host, port=port, debug=debug_enabled)
