
import sqlite3
from pathlib import Path
from contextlib import contextmanager

from agent.config import DB_PATH, SQL_PATH


@contextmanager
def get_connection(db_path=DB_PATH):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database(db_path=DB_PATH, reset=False):
    db_path = Path(db_path)

    if db_path.exists():
        if not reset:
            return db_path
        db_path.unlink()

    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))

    try:
        conn.execute("PRAGMA foreign_keys = OFF")

        conn.executescript(
            SQL_PATH.read_text(encoding="utf-8-sig")
        )

        conn.commit()

        violations = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise ValueError(
                f"Foreign key violations: {violations}"
            )

    except Exception:
        conn.close()
        db_path.unlink(missing_ok=True)
        raise

    finally:
        conn.close()

    return db_path


def get_database_stats(db_path=DB_PATH):
    tables = [
        "customers",
        "courses",
        "orders",
        "refunds",
        "certificates",
    ]

    with get_connection(db_path) as conn:
        return {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }
