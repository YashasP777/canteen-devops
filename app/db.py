"""Tiny database layer.

Production (Docker) uses PostgreSQL. Tests use a local SQLite file, so the
test suite runs anywhere (including GitHub Actions) without a real database.
All SQL is written with "?" placeholders and converted for PostgreSQL.
"""
import sqlite3
import time

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id           SERIAL PRIMARY KEY,
    student_name TEXT NOT NULL,
    item         TEXT NOT NULL,
    quantity     INTEGER NOT NULL,
    amount       INTEGER NOT NULL,
    status       TEXT NOT NULL,
    created_at   DOUBLE PRECISION NOT NULL,
    ready_at     DOUBLE PRECISION
)
"""

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_name TEXT NOT NULL,
    item         TEXT NOT NULL,
    quantity     INTEGER NOT NULL,
    amount       INTEGER NOT NULL,
    status       TEXT NOT NULL,
    created_at   REAL NOT NULL,
    ready_at     REAL
)
"""


class Database:
    def __init__(self, url):
        self.url = url
        self.is_postgres = url.startswith(("postgres://", "postgresql://"))

    # -- connection helpers -------------------------------------------------
    def _connect(self):
        if self.is_postgres:
            import psycopg2  # imported lazily so tests don't need it

            return psycopg2.connect(self.url, connect_timeout=3)
        path = self.url.replace("sqlite:///", "", 1)
        return sqlite3.connect(path)

    def _sql(self, sql):
        return sql.replace("?", "%s") if self.is_postgres else sql

    def query(self, sql, params=()):
        """Run a SELECT (or ... RETURNING) and return a list of dicts."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._sql(sql), params)
            cols = [c[0] for c in cur.description]
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]
            conn.commit()
            return rows
        finally:
            conn.close()

    def execute(self, sql, params=()):
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._sql(sql), params)
            conn.commit()
        finally:
            conn.close()

    # -- setup ---------------------------------------------------------------
    def init_schema(self, retries=30, delay=2):
        """Create tables, retrying while the database container starts up."""
        schema = POSTGRES_SCHEMA if self.is_postgres else SQLITE_SCHEMA
        for attempt in range(1, retries + 1):
            try:
                self.execute(schema)
                return
            except Exception as exc:  # noqa: BLE001 - any DB error means "not ready yet"
                if attempt == retries:
                    raise
                print(f"[db] not ready ({exc}); retry {attempt}/{retries}", flush=True)
                time.sleep(delay)

    def ping(self):
        self.query("SELECT 1 AS ok")
