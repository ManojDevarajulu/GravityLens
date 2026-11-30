"""Real-PostgreSQL test support. Every table is TEMP and shadows the warehouse for one session."""

import os
import re
import unittest
from pathlib import Path

import psycopg2

DDL_PATH = Path(__file__).resolve().parents[2] / "docs" / "ddl.sql"
TABLES = ("galaxy", "event", "candidate")


def connect_with_temp_schema():
    """Return a connection whose galaxy/event/candidate tables are session-local copies of ddl.sql."""
    try:
        conn = psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5433"),
            dbname=os.getenv("DB_NAME", "gravity_lens"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "password123"),
            connect_timeout=2,
        )
    except psycopg2.OperationalError as exc:
        raise unittest.SkipTest(f"PostgreSQL unavailable: {exc}")

    ddl = DDL_PATH.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        for table in TABLES:
            body = re.search(rf"CREATE TABLE {table} \(.*?\n\);", ddl, re.S).group(0)
            cur.execute(body.replace("CREATE TABLE", "CREATE TEMP TABLE", 1))
        # Refuse to run if any name could still resolve to a permanent table.
        for table in TABLES:
            cur.execute("SELECT relpersistence FROM pg_class WHERE oid = %s::regclass;", (table,))
            if cur.fetchone()[0] != "t":
                raise RuntimeError(f"{table} does not resolve to a temp table")
    conn.commit()
    return conn


def add_galaxy(conn, galaxy_id, pixel, distance, luminosity, redshift_type="s"):
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO galaxy (galaxy_id, ra, dec, redshift_type, luminosity_distance_mpc,
                b_band_luminosity_solar, healpix_nside64, healpix_nside512, completeness_fraction)
            VALUES (%s, 10.0, 20.0, %s, %s, %s, 1, %s, 0.5);
            """,
            (galaxy_id, redshift_type, distance, luminosity, pixel),
        )
    conn.commit()
