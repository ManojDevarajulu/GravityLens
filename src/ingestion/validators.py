"""Phase 1 data quality and spatial warehouse validation checks."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

NSIDE64_NPIX = 12 * (64 ** 2)
NSIDE512_NPIX = 12 * (512 ** 2)


def validate_galaxy_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    """Validate transformed galaxy records against Phase 0 Data Dictionary invariants."""
    errors: List[str] = []
    if df.empty:
        return {"passed": False, "row_count": 0, "errors": ["DataFrame is empty."], "metrics": {}}

    ra_col = "ra" if "ra" in df.columns else "RA"
    dec_col = "dec" if "dec" in df.columns else "dec"

    if ra_col in df.columns:
        bad_ra = int(((df[ra_col] < 0.0) | (df[ra_col] > 360.0) | df[ra_col].isna()).sum())
        if bad_ra:
            errors.append(f"{bad_ra} rows have invalid RA outside [0, 360].")

    if dec_col in df.columns:
        bad_dec = int(((df[dec_col] < -90.0) | (df[dec_col] > 90.0) | df[dec_col].isna()).sum())
        if bad_dec:
            errors.append(f"{bad_dec} rows have invalid Dec outside [-90, 90].")

    if "healpix_nside64" in df.columns:
        bad_hp64 = int(((df["healpix_nside64"] < 0) | (df["healpix_nside64"] >= NSIDE64_NPIX)).sum())
        if bad_hp64:
            errors.append(f"{bad_hp64} rows have invalid healpix_nside64 outside [0, {NSIDE64_NPIX - 1}].")

    if "healpix_nside512" in df.columns:
        bad_hp512 = int(((df["healpix_nside512"] < 0) | (df["healpix_nside512"] >= NSIDE512_NPIX)).sum())
        if bad_hp512:
            errors.append(f"{bad_hp512} rows have invalid healpix_nside512 outside [0, {NSIDE512_NPIX - 1}].")

    if "completeness_fraction" in df.columns:
        valid_cf = df["completeness_fraction"].dropna()
        bad_cf = int(((valid_cf < 0.0) | (valid_cf > 1.0)).sum())
        if bad_cf:
            errors.append(f"{bad_cf} rows have completeness_fraction outside [0.0, 1.0].")

    if "b_band_luminosity_solar" in df.columns:
        valid_lb = df["b_band_luminosity_solar"].dropna()
        bad_lb = int((valid_lb <= 0.0).sum())
        if bad_lb:
            errors.append(f"{bad_lb} rows have non-positive b_band_luminosity_solar.")

    if "extinction_flag" in df.columns:
        bad_ext = int((~df["extinction_flag"].isin([0, 1])).sum())
        if bad_ext:
            errors.append(f"{bad_ext} rows have invalid extinction_flag (must be 0 or 1).")

    metrics = {
        "row_count": int(len(df)),
        "b_band_missing_fraction": float(df["b_band_luminosity_missing"].mean())
        if "b_band_luminosity_missing" in df.columns
        else None,
        "local_group_imputed_count": int(df["local_group_imputed"].sum())
        if "local_group_imputed" in df.columns
        else None,
        "extinction_zone_fraction": float(df["extinction_flag"].mean())
        if "extinction_flag" in df.columns
        else None,
    }
    return {
        "passed": len(errors) == 0,
        "row_count": int(len(df)),
        "errors": errors,
        "metrics": metrics,
    }


def validate_completeness_surface(surface_df: pd.DataFrame) -> Dict[str, Any]:
    """Validate NSIDE 64 completeness surface coverage and bounds."""
    errors: List[str] = []
    if surface_df.empty:
        return {"passed": False, "errors": ["Completeness surface is empty."]}

    n_pix = int(surface_df["healpix_nside64"].nunique())
    if n_pix != NSIDE64_NPIX:
        errors.append(f"Expected {NSIDE64_NPIX} NSIDE-64 pixels, found {n_pix}.")

    cf = surface_df["completeness_fraction"]
    if cf.isna().any() or ((cf < 0.0) | (cf > 1.0)).any():
        errors.append("completeness_fraction contains NaNs or values outside [0.0, 1.0].")

    unc = surface_df["completeness_uncertainty"]
    if unc.isna().any() or (unc < 0.0).any():
        errors.append("completeness_uncertainty contains NaNs or negative values.")

    return {
        "passed": len(errors) == 0,
        "unique_pixels": n_pix,
        "shell_count": int(surface_df["shell_index"].nunique()),
        "errors": errors,
    }


def benchmark_crossmatch_latency(conn, test_pixels: List[int] | None = None) -> Dict[str, Any]:
    """
    Measure HEALPix NSIDE-512 index query latency and pgSphere cone query latency.
    Phase 1 SLA: sub-second (< 1.0s) spatial crossmatch query performance.
    """
    if test_pixels is None:
        # 500 contiguous NSIDE-512 pixels (~6.5 deg^2 test localization patch)
        test_pixels = list(range(100_000, 100_500))

    with conn.cursor() as cur:
        t0 = time.perf_counter()
        cur.execute(
            """
            SELECT galaxy_id, ra, dec, luminosity_distance_mpc,
                   b_band_luminosity_solar, completeness_fraction
            FROM galaxy
            WHERE healpix_nside512 = ANY(%s)
              AND luminosity_distance_mpc BETWEEN 50.0 AND 250.0;
            """,
            (test_pixels,),
        )
        hp_rows = cur.fetchall()
        healpix_elapsed = time.perf_counter() - t0

        t1 = time.perf_counter()
        cur.execute(
            """
            SELECT galaxy_id, ra, dec, luminosity_distance_mpc
            FROM galaxy
            WHERE coords @ scircle(spoint(radians(197.45), radians(-23.38)), radians(2.0))
              AND luminosity_distance_mpc BETWEEN 20.0 AND 80.0;
            """
        )
        pgs_rows = cur.fetchall()
        pgsphere_elapsed = time.perf_counter() - t1

    return {
        "healpix_query_seconds": round(healpix_elapsed, 4),
        "healpix_rows_returned": len(hp_rows),
        "healpix_sub_second": healpix_elapsed < 1.0,
        "pgsphere_cone_query_seconds": round(pgsphere_elapsed, 4),
        "pgsphere_rows_returned": len(pgs_rows),
        "pgsphere_sub_second": pgsphere_elapsed < 1.0,
    }


def validate_database_warehouse(conn) -> Dict[str, Any]:
    """Run full Phase 1 warehouse checks against a live PostgreSQL instance."""
    errors: List[str] = []
    with conn.cursor() as cur:
        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'pg_sphere';")
        pg_sphere_ok = cur.fetchone() is not None
        if not pg_sphere_ok:
            errors.append("pg_sphere extension is not enabled.")

        cur.execute(
            """
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE coords IS NULL),
                COUNT(*) FILTER (WHERE completeness_fraction IS NULL),
                COUNT(*) FILTER (WHERE b_band_luminosity_missing = 1),
                COUNT(*) FILTER (WHERE completeness_fraction < 0 OR completeness_fraction > 1),
                COUNT(*) FILTER (WHERE extinction_flag = 1),
                COUNT(*) FILTER (WHERE local_group_imputed = 1),
                AVG(completeness_fraction)
            FROM galaxy;
            """
        )
        (
            total_galaxies,
            null_coords,
            null_completeness,
            missing_b_band,
            invalid_completeness,
            extinction_count,
            lg_imputed_count,
            avg_completeness,
        ) = cur.fetchone()

        if total_galaxies == 0:
            errors.append("galaxy table is empty.")
        if null_coords > 0:
            errors.append(f"{null_coords} galaxies have NULL pgSphere coords.")
        if null_completeness > 0:
            errors.append(f"{null_completeness} galaxies have NULL completeness_fraction.")
        if invalid_completeness > 0:
            errors.append(f"{invalid_completeness} galaxies have completeness_fraction outside [0, 1].")

        cur.execute(
            """
            SELECT indexname FROM pg_indexes WHERE tablename = 'galaxy';
            """
        )
        indexes = sorted(row[0] for row in cur.fetchall())
        for req_idx in ("idx_galaxy_nside512", "idx_galaxy_nside64", "idx_galaxy_coords_gist"):
            if req_idx not in indexes:
                errors.append(f"Missing required index: {req_idx}")

    latency = benchmark_crossmatch_latency(conn) if total_galaxies > 0 else {}
    if latency and not latency.get("healpix_sub_second", False):
        errors.append(
            f"HEALPix crossmatch latency {latency['healpix_query_seconds']}s exceeded 1.0s SLA."
        )

    return {
        "passed": len(errors) == 0,
        "pg_sphere_enabled": pg_sphere_ok,
        "total_galaxies": int(total_galaxies),
        "null_coords": int(null_coords),
        "null_completeness": int(null_completeness),
        "b_band_missing_count": int(missing_b_band),
        "b_band_missing_pct": round((missing_b_band / total_galaxies) * 100.0, 2) if total_galaxies else 0.0,
        "extinction_zone_count": int(extinction_count),
        "local_group_imputed_count": int(lg_imputed_count),
        "mean_completeness_fraction": round(float(avg_completeness), 4) if avg_completeness is not None else None,
        "indexes": indexes,
        "latency_benchmark": latency,
        "errors": errors,
    }


if __name__ == "__main__":
    from src.database.connection import get_db_connection, release_db_connection

    connection = get_db_connection()
    if connection is None:
        raise SystemExit("Could not connect to database.")
    try:
        report = validate_database_warehouse(connection)
        out = Path("data/processed/warehouse_validation.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        if not report["passed"]:
            raise SystemExit(1)
    finally:
        release_db_connection(connection)
