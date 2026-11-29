"""Stage 1: Spatial & coarse distance filtering against the PostgreSQL galaxy warehouse."""

from __future__ import annotations

import io
from typing import List, Tuple

import pandas as pd

PIXEL_BATCH_SIZE = 10_000
MAX_SPATIAL_CANDIDATES = 100_000
MAX_FINAL_CANDIDATES = 50_000
TEMP_TABLE_PIXEL_THRESHOLD = 20_000

_GALAXY_SELECT_SQL = """
    SELECT
        galaxy_id,
        ra,
        dec,
        redshift,
        redshift_type,
        luminosity_distance_mpc,
        luminosity_distance_err_mpc,
        b_band_luminosity_solar,
        b_band_luminosity_missing,
        stellar_mass_proxy_solar,
        healpix_nside64,
        healpix_nside512,
        completeness_fraction,
        completeness_uncertainty,
        high_completeness_uncertainty_flag,
        extinction_flag,
        local_group_imputed
    FROM galaxy
    WHERE healpix_nside512 = ANY(%s)
      AND luminosity_distance_mpc IS NOT NULL;
"""


def _fetch_pixel_batches(conn, pixel_ids: List[int]) -> pd.DataFrame:
    if not pixel_ids:
        return pd.DataFrame()

    frames: List[pd.DataFrame] = []
    for start in range(0, len(pixel_ids), PIXEL_BATCH_SIZE):
        batch = pixel_ids[start : start + PIXEL_BATCH_SIZE]
        frames.append(pd.read_sql_query(_GALAXY_SELECT_SQL, conn, params=(batch,)))

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def _fetch_via_temp_table(
    conn,
    pixels_df: pd.DataFrame,
    max_spatial_candidates: int,
    max_final_candidates: int,
) -> Tuple[pd.DataFrame, float]:
    """
    Fast server-side join for large localization regions (> 20k NSIDE-512 pixels).
    Uploads credible pixels via COPY into a TEMP TABLE, applies the 99% -> 90%
    fallback if spatial count exceeds `max_spatial_candidates`, applies a conservative
    3-sigma SQL distance pre-filter, and caps extreme all-sky sets to `max_final_candidates`.
    """
    cols = [
        "healpix_nside512",
        "gw_pixel_probability",
        "prob_density_sr",
        "dist_mu",
        "dist_sigma",
        "dist_norm",
        "in_90_region",
    ]
    upload_df = pixels_df[cols].copy()
    upload_df["healpix_nside512"] = upload_df["healpix_nside512"].astype("Int64")
    upload_df["in_90_region"] = upload_df["in_90_region"].astype(bool)

    buf = io.StringIO()
    upload_df.to_csv(buf, index=False, header=False, sep="\t", na_rep="\\N")
    buf.seek(0)

    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TEMP TABLE IF NOT EXISTS tmp_skymap_pixels (
                healpix_nside512 INT4 PRIMARY KEY,
                gw_pixel_probability DOUBLE PRECISION NOT NULL,
                prob_density_sr DOUBLE PRECISION NOT NULL,
                dist_mu DOUBLE PRECISION,
                dist_sigma DOUBLE PRECISION,
                dist_norm DOUBLE PRECISION,
                in_90_region BOOLEAN NOT NULL
            ) ON COMMIT DROP;
            TRUNCATE TABLE tmp_skymap_pixels;
            """
        )
        cur.copy_expert(
            f"COPY tmp_skymap_pixels ({', '.join(cols)}) FROM STDIN WITH CSV DELIMITER E'\\t' NULL '\\N'",
            buf,
        )
        cur.execute("ANALYZE tmp_skymap_pixels;")

        # Stop counting as soon as we exceed max_spatial_candidates to avoid full-table scans on all-sky events
        cur.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT 1
                FROM galaxy g
                JOIN tmp_skymap_pixels p ON g.healpix_nside512 = p.healpix_nside512
                WHERE g.luminosity_distance_mpc IS NOT NULL
                  AND p.dist_mu > 0 AND p.dist_sigma > 0
                  AND ABS(g.luminosity_distance_mpc - p.dist_mu) <= 3.0 * SQRT(
                        POWER(p.dist_sigma, 2) + POWER(
                            COALESCE(NULLIF(g.luminosity_distance_err_mpc, 0),
                                     CASE WHEN g.redshift_type = 'p' THEN 0.05 ELSE 0.005 END * g.luminosity_distance_mpc),
                            2
                        ) + 1.0
                  )
                LIMIT %s
            ) sub;
            """,
            (int(max_spatial_candidates) + 1,),
        )
        count_99 = int(cur.fetchone()[0])

        level_used = 0.99
        where_90 = ""
        if count_99 > max_spatial_candidates:
            level_used = 0.90
            where_90 = "AND p.in_90_region = TRUE"

        query = f"""
            SELECT
                g.galaxy_id,
                g.ra,
                g.dec,
                g.redshift,
                g.redshift_type,
                g.luminosity_distance_mpc,
                g.luminosity_distance_err_mpc,
                g.b_band_luminosity_solar,
                g.b_band_luminosity_missing,
                g.stellar_mass_proxy_solar,
                g.healpix_nside64,
                g.healpix_nside512,
                g.completeness_fraction,
                g.completeness_uncertainty,
                g.high_completeness_uncertainty_flag,
                g.extinction_flag,
                g.local_group_imputed,
                p.gw_pixel_probability,
                p.prob_density_sr,
                p.dist_mu,
                p.dist_sigma,
                p.dist_norm
            FROM galaxy g
            JOIN tmp_skymap_pixels p ON g.healpix_nside512 = p.healpix_nside512
            WHERE g.luminosity_distance_mpc IS NOT NULL
              AND g.luminosity_distance_mpc > 0
              AND g.luminosity_distance_mpc <= 1000.0
              AND p.dist_mu > 0 AND p.dist_sigma > 0
              {where_90}
              AND ABS(g.luminosity_distance_mpc - p.dist_mu) <= 3.0 * SQRT(
                    POWER(p.dist_sigma, 2) + POWER(
                        COALESCE(NULLIF(g.luminosity_distance_err_mpc, 0),
                                 CASE WHEN g.redshift_type = 'p' THEN 0.05 ELSE 0.005 END * g.luminosity_distance_mpc),
                        2
                    ) + 1.0
              )
            ORDER BY p.gw_pixel_probability * COALESCE(g.b_band_luminosity_solar, 1.0) DESC
            LIMIT %s;
        """
        cur.execute(query, (int(max_final_candidates),))
        rows = cur.fetchall()
        colnames = [desc[0] for desc in cur.description]

    conn.commit()
    return pd.DataFrame(rows, columns=colnames), level_used


def query_spatial_candidates(
    conn,
    pixels_df: pd.DataFrame,
    max_spatial_candidates: int = MAX_SPATIAL_CANDIDATES,
    max_final_candidates: int = MAX_FINAL_CANDIDATES,
) -> Tuple[pd.DataFrame, float]:
    """
    Execute Stage 1 spatial filter using the 99% credible region pixels.
    Automatically restricts to the 90% credible region if candidate count
    exceeds `max_spatial_candidates`. Uses server-side TEMP TABLE join for
    large sky maps (> 20,000 NSIDE-512 pixels).
    """
    if pixels_df.empty:
        return pd.DataFrame(), 0.99

    if conn is not None and len(pixels_df) > TEMP_TABLE_PIXEL_THRESHOLD:
        return _fetch_via_temp_table(
            conn,
            pixels_df,
            max_spatial_candidates=max_spatial_candidates,
            max_final_candidates=max_final_candidates,
        )

    pixels_99 = pixels_df["healpix_nside512"].astype(int).tolist()
    spatial_df = _fetch_pixel_batches(conn, pixels_99)
    level_used = 0.99

    if len(spatial_df) > max_spatial_candidates and "in_90_region" in pixels_df.columns:
        pixels_90_df = pixels_df[pixels_df["in_90_region"]]
        if not pixels_90_df.empty:
            spatial_df = _fetch_pixel_batches(
                conn, pixels_90_df["healpix_nside512"].astype(int).tolist()
            )
            pixels_df = pixels_90_df
            level_used = 0.90

    if spatial_df.empty:
        return spatial_df, level_used

    merged = spatial_df.merge(
        pixels_df[
            [
                "healpix_nside512",
                "gw_pixel_probability",
                "prob_density_sr",
                "dist_mu",
                "dist_sigma",
                "dist_norm",
            ]
        ],
        on="healpix_nside512",
        how="inner",
    )
    return merged, level_used
