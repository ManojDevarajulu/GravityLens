"""Ensure all Phase 1 PostgreSQL spatial & HEALPix indices exist and run ANALYZE."""

from __future__ import annotations

from src.database.connection import get_db_connection, release_db_connection

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_galaxy_nside512 ON galaxy(healpix_nside512);",
    "CREATE INDEX IF NOT EXISTS idx_galaxy_nside64 ON galaxy(healpix_nside64);",
    "CREATE INDEX IF NOT EXISTS idx_galaxy_coords_gist ON galaxy USING GIST(coords);",
    "CREATE INDEX IF NOT EXISTS idx_galaxy_distance ON galaxy(luminosity_distance_mpc);",
    "ANALYZE galaxy;",
]


def build_indices() -> None:
    """Create missing warehouse indices and update query planner statistics."""
    conn = get_db_connection()
    if conn is None:
        raise RuntimeError("Could not connect to PostgreSQL database.")
    try:
        with conn.cursor() as cur:
            for stmt in INDEX_STATEMENTS:
                print(f"Executing: {stmt}")
                cur.execute(stmt)
        conn.commit()
        print("All spatial and HEALPix indices verified and analyzed.")
    finally:
        release_db_connection(conn)


if __name__ == "__main__":
    build_indices()
