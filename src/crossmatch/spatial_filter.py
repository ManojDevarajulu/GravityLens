"""Stage 1: server-side spatial and distance-window filtering against the galaxy warehouse."""

from __future__ import annotations

from dataclasses import dataclass
import io

import pandas as pd

from src.crossmatch.distance_filter import (
    DEFAULT_PHOTOZ_REL_ERR,
    DEFAULT_SPECZ_REL_ERR,
    DISTANCE_WINDOW_SIGMA,
    MAX_CATALOG_DISTANCE_MPC,
    MIN_EFFECTIVE_SIGMA_MPC,
)

MAX_SPATIAL_CANDIDATES = 100_000
MAX_FINAL_CANDIDATES = 50_000

_PIXEL_COLUMNS = [
    "healpix_nside512",
    "gw_pixel_probability",
    "prob_density_sr",
    "dist_mu",
    "dist_sigma",
    "dist_norm",
    "in_90_region",
]

# Same rules as apply_distance_filter. PostgreSQL sorts NaN above Infinity,
# so the upper bounds also reject NaN.
_MATCH_SQL = f"""
    FROM galaxy g
    JOIN tmp_skymap_pixels p ON g.healpix_nside512 = p.healpix_nside512
    CROSS JOIN LATERAL (
        SELECT GREATEST(
            SQRT(POWER(p.dist_sigma, 2) + POWER(
                CASE WHEN g.luminosity_distance_err_mpc > 0 AND g.luminosity_distance_err_mpc < 'Infinity'
                     THEN g.luminosity_distance_err_mpc
                     ELSE CASE WHEN g.redshift_type = 'p' THEN {DEFAULT_PHOTOZ_REL_ERR}
                               ELSE {DEFAULT_SPECZ_REL_ERR} END * g.luminosity_distance_mpc
                END, 2)),
            {MIN_EFFECTIVE_SIGMA_MPC}
        ) AS sigma_eff
    ) s
    WHERE g.luminosity_distance_mpc > 0
      AND g.luminosity_distance_mpc <= {MAX_CATALOG_DISTANCE_MPC}
      AND p.dist_mu > '-Infinity' AND p.dist_mu < 'Infinity'
      AND p.dist_sigma > 0 AND p.dist_sigma < 'Infinity'
      AND p.dist_norm > 0 AND p.dist_norm < 'Infinity'
      AND ABS(g.luminosity_distance_mpc - p.dist_mu) <= {DISTANCE_WINDOW_SIGMA} * s.sigma_eff
"""

# Relative probability per unit volume (NSIDE=512 pixels share one solid angle).
_VOLUME_DENSITY_SQL = (
    "p.gw_pixel_probability * p.dist_norm "
    "* EXP(-0.5 * POWER((g.luminosity_distance_mpc - p.dist_mu) / s.sigma_eff, 2)) / s.sigma_eff"
)


@dataclass
class SpatialResult:
    """Candidates retained by Stage 1 and how much was left out."""

    candidates: pd.DataFrame
    credible_level_used: float
    matched_count: int

    @property
    def truncated(self) -> bool:
        return self.matched_count > len(self.candidates)


def query_spatial_candidates(
    conn,
    pixels_df: pd.DataFrame,
    max_spatial_candidates: int = MAX_SPATIAL_CANDIDATES,
    max_final_candidates: int = MAX_FINAL_CANDIDATES,
) -> SpatialResult:
    """
    Match galaxies to the 99% credible region and the 3-sigma distance window.

    Falls back to the 90% region if more than `max_spatial_candidates` galaxies match.
    If more than `max_final_candidates` still match, keeps those with the highest
    volume probability density x B-band luminosity (missing luminosity ranks last).
    """
    if pixels_df.empty:
        return SpatialResult(pd.DataFrame(), 0.99, 0)

    upload_df = pixels_df[_PIXEL_COLUMNS].copy()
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
            f"COPY tmp_skymap_pixels ({', '.join(_PIXEL_COLUMNS)}) "
            "FROM STDIN WITH CSV DELIMITER E'\\t' NULL '\\N'",
            buf,
        )
        cur.execute("ANALYZE tmp_skymap_pixels;")

        cur.execute(f"SELECT COUNT(*), COUNT(*) FILTER (WHERE p.in_90_region) {_MATCH_SQL};")
        matched_99, matched_90 = (int(v) for v in cur.fetchone())

        level_used, matched, region_filter = 0.99, matched_99, ""
        if matched_99 > max_spatial_candidates:
            level_used, matched, region_filter = 0.90, matched_90, "AND p.in_90_region"

        cur.execute(
            f"""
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
            {_MATCH_SQL}
              {region_filter}
            ORDER BY
                {_VOLUME_DENSITY_SQL} * COALESCE(g.b_band_luminosity_solar, 0.0) DESC,
                {_VOLUME_DENSITY_SQL} DESC,
                g.galaxy_id
            LIMIT %s;
            """,
            (int(max_final_candidates),),
        )
        rows = cur.fetchall()
        colnames = [desc[0] for desc in cur.description]

    conn.commit()
    return SpatialResult(pd.DataFrame(rows, columns=colnames), level_used, matched)
