import sqlite3
import json
import os
from contextlib import closing
from pathlib import Path
from typing import Any

from app.database.base import DEFAULT_DATABASE_NAME, SCHEMA_SQL


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("LEADFLOW_DATA_DIR", str(PROJECT_ROOT / "data")))
DEFAULT_DATABASE_PATH = DATA_DIR / DEFAULT_DATABASE_NAME


def get_database_path() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DEFAULT_DATABASE_PATH


def connect(database_path: Path | None = None) -> sqlite3.Connection:
    path = database_path or get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(database_path: Path | None = None) -> Path:
    path = database_path or get_database_path()
    with closing(connect(path)) as connection:
        connection.executescript(SCHEMA_SQL)
        existing_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(inquiries)")
        }
        if "status" not in existing_columns:
            connection.execute(
                "ALTER TABLE inquiries ADD COLUMN status TEXT NOT NULL DEFAULT 'success'"
            )
        if "extraction_mode" not in existing_columns:
            connection.execute(
                "ALTER TABLE inquiries ADD COLUMN extraction_mode TEXT NOT NULL DEFAULT 'deterministic'"
            )
        if "processing_ms" not in existing_columns:
            connection.execute(
                "ALTER TABLE inquiries ADD COLUMN processing_ms INTEGER NOT NULL DEFAULT 0"
            )
        connection.commit()
    return path


def save_inquiry(
    original_message: str,
    extraction_json: str,
    database_path: Path | None = None,
    status: str = "success",
    extraction_mode: str = "deterministic",
    processing_ms: int = 0,
) -> int:
    extraction = json.loads(extraction_json)

    def scalar(key: str) -> str | None:
        value = extraction.get(key)
        if isinstance(value, dict):
            value = value.get("value")
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    with closing(connect(database_path)) as connection:
        cursor = connection.execute(
            """
            INSERT INTO inquiries
                (original_message, extraction_json, status, extraction_mode, processing_ms)
            VALUES (?, ?, ?, ?, ?)
            """,
            (original_message, extraction_json, status, extraction_mode, processing_ms),
        )
        connection.commit()
        inquiry_id = int(cursor.lastrowid)

        email = scalar("email")
        phone = scalar("phone") or (extraction.get("phones")[0] if extraction.get("phones") else None)
        customer_id = None
        if email:
            customer = connection.execute(
                "SELECT id FROM customers WHERE email = ?", (email,)
            ).fetchone()
            if customer:
                customer_id = customer["id"]
            else:
                cursor = connection.execute(
                    """
                    INSERT INTO customers (full_name, email, phone, company, location)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        scalar("customer_name"),
                        email,
                        phone,
                        scalar("company"),
                        scalar("location"),
                    ),
                )
                customer_id = cursor.lastrowid
        elif scalar("customer_name") or phone or scalar("company"):
            cursor = connection.execute(
                """
                INSERT INTO customers (full_name, email, phone, company, location)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    scalar("customer_name"),
                    email,
                    phone,
                    scalar("company"),
                    scalar("location"),
                ),
            )
            customer_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO leads (inquiry_id, customer_id, extraction_json)
            VALUES (?, ?, ?)
            """,
            (inquiry_id, customer_id, extraction_json),
        )
        connection.commit()
        return inquiry_id


def list_inquiries(limit: int = 50, database_path: Path | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 500))
    with closing(connect(database_path)) as connection:
        rows = connection.execute(
            """
            SELECT id, original_message, extraction_json, created_at,
                   status, extraction_mode, processing_ms
            FROM inquiries
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        {
            "id": row["id"],
            "original_message": row["original_message"],
            "extraction": row["extraction_json"],
            "created_at": row["created_at"],
            "status": row["status"],
            "extraction_mode": row["extraction_mode"],
            "processing_ms": row["processing_ms"],
        }
        for row in rows
    ]


def count_inquiries(database_path: Path | None = None) -> int:
    with closing(connect(database_path)) as connection:
        return int(connection.execute("SELECT COUNT(*) FROM inquiries").fetchone()[0])


def get_inquiry(inquiry_id: int, database_path: Path | None = None) -> dict[str, Any] | None:
    with closing(connect(database_path)) as connection:
        row = connection.execute(
            """
            SELECT id, original_message, extraction_json, created_at,
                   status, extraction_mode, processing_ms
            FROM inquiries WHERE id = ?
            """,
            (inquiry_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "original_message": row["original_message"],
        "extraction": row["extraction_json"],
        "created_at": row["created_at"],
        "status": row["status"],
        "extraction_mode": row["extraction_mode"],
        "processing_ms": row["processing_ms"],
    }


def update_inquiry(
    inquiry_id: int,
    original_message: str,
    extraction_json: str,
    database_path: Path | None = None,
) -> bool:
    with closing(connect(database_path)) as connection:
        cursor = connection.execute(
            """
            UPDATE inquiries
            SET original_message = ?, extraction_json = ?, status = 'success'
            WHERE id = ?
            """,
            (original_message, extraction_json, inquiry_id),
        )
        connection.commit()
        return cursor.rowcount > 0


def delete_inquiry(inquiry_id: int, database_path: Path | None = None) -> bool:
    with closing(connect(database_path)) as connection:
        cursor = connection.execute("DELETE FROM inquiries WHERE id = ?", (inquiry_id,))
        connection.commit()
        return cursor.rowcount > 0


def dashboard_stats(database_path: Path | None = None) -> dict[str, Any]:
    with closing(connect(database_path)) as connection:
        total = int(connection.execute("SELECT COUNT(*) FROM inquiries").fetchone()[0])
        success = int(
            connection.execute("SELECT COUNT(*) FROM inquiries WHERE status = 'success'").fetchone()[0]
        )
        failed = int(
            connection.execute("SELECT COUNT(*) FROM inquiries WHERE status = 'failed'").fetchone()[0]
        )
        average_ms = connection.execute(
            "SELECT COALESCE(AVG(processing_ms), 0) FROM inquiries"
        ).fetchone()[0]
        modes = connection.execute(
            """
            SELECT extraction_mode, COUNT(*) AS count
            FROM inquiries GROUP BY extraction_mode
            """
        ).fetchall()
    return {
        "total": total,
        "success": success,
        "failed": failed,
        "average_processing_ms": round(float(average_ms), 1),
        "modes": {row["extraction_mode"]: row["count"] for row in modes},
    }