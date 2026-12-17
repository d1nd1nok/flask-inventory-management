"""Database seam module providing isolated, context-managed SQLite access."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from flask import current_app
from werkzeug.security import generate_password_hash

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "design.sql"


def get_db_connection(
    db_path: str | Path,
    *,
    enable_foreign_keys: bool = True,
) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row factory and FK enforcement."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    if enable_foreign_keys:
        conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(
    db_path: str | Path,
    *,
    enable_foreign_keys: bool = True,
    commit: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Context manager that guarantees commit/rollback and connection closure."""
    conn = get_db_connection(db_path, enable_foreign_keys=enable_foreign_keys)
    try:
        yield conn
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def open_app_db(*, commit: bool = False):
    """Open a context-managed DB session using the active Flask app config."""
    return db_session(
        current_app.config["DATABASE_PATH"],
        enable_foreign_keys=current_app.config.get("ENABLE_FOREIGN_KEYS", True),
        commit=commit,
    )


def init_database(
    db_path: str | Path,
    *,
    schema_path: str | Path = DEFAULT_SCHEMA_PATH,
    default_admin_username: str = "admin",
    default_admin_secret: str | None = None,
    enable_foreign_keys: bool = True,
) -> None:
    """Idempotently initialize schema from design.sql and ensure admin_users exists."""
    schema_file = Path(schema_path)
    with db_session(
        db_path, enable_foreign_keys=enable_foreign_keys, commit=True
    ) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='Product'"
        )
        if cursor.fetchone() is None and schema_file.exists():
            conn.executescript(schema_file.read_text(encoding="utf-8"))

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_users (
                id INTEGER PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            )
            """
        )

        cursor.execute(
            "SELECT COUNT(*) FROM admin_users WHERE username = ?",
            (default_admin_username,),
        )
        if cursor.fetchone()[0] == 0 and default_admin_secret:
            cursor.execute(
                "INSERT INTO admin_users (username, password_hash) VALUES (?, ?)",
                (default_admin_username, generate_password_hash(default_admin_secret)),
            )
