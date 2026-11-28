"""Non-interactive database initialization script for GravLens-MMA."""

from __future__ import annotations

import os
from pathlib import Path
import time

from dotenv import load_dotenv
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

load_dotenv()


def setup_database(ddl_path: Path = Path("docs/ddl.sql"), retries: int = 10) -> None:
    """Create the target database if absent and apply docs/ddl.sql."""
    host = os.getenv("DB_HOST", "localhost")
    port = int(os.getenv("DB_PORT", "5433"))
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "password123")
    db_name = os.getenv("DB_NAME", "gravity_lens")

    last_err = None
    for attempt in range(1, retries + 1):
        try:
            admin_conn = psycopg2.connect(
                host=host, port=port, user=user, password=password, database="postgres"
            )
            admin_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
            with admin_conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (db_name,))
                if cur.fetchone() is None:
                    cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
                    print(f"Created database '{db_name}'.")
                else:
                    print(f"Database '{db_name}' already exists.")
            admin_conn.close()
            break
        except psycopg2.OperationalError as exc:
            last_err = exc
            print(f"Waiting for PostgreSQL ({attempt}/{retries})...")
            time.sleep(2)
    else:
        raise RuntimeError(f"Could not connect to PostgreSQL: {last_err}")

    ddl_sql = ddl_path.read_text(encoding="utf-8")
    conn = psycopg2.connect(
        host=host, port=port, user=user, password=password, database=db_name
    )
    try:
        with conn.cursor() as cur:
            cur.execute(ddl_sql)
        conn.commit()
        print(f"Applied DDL from {ddl_path} (pg_sphere, tables, and indices ready).")
    finally:
        conn.close()


if __name__ == "__main__":
    setup_database()
