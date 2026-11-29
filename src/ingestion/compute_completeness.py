"""Anisotropic B-band completeness masking for the GLADE+ galaxy warehouse."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

from astropy.io import fits
from astropy_healpix import HEALPix
import astropy.units as u
import numpy as np
import pandas as pd
from scipy.special import gamma as gamma_fn

SOLAR_ABS_MAG_B = 5.36
DEFAULT_COSMO_H = 0.674  # Planck 2018 H0 = 67.4 km/s/Mpc
DEFAULT_NSIDE = 64
DEFAULT_SHELL_STEP_MPC = 50.0
DEFAULT_MAX_DISTANCE_MPC = 500.0
REFERENCE_DISTANCE_MPC = 100.0
HIGH_UNCERTAINTY_THRESHOLD = 0.20


@dataclass(frozen=True)
class SchechterParams:
    """Schechter B-band luminosity function parameters in h-normalized units."""

    name: str
    phi_star_h3_mpc3: float
    m_star_minus_5logh: float
    alpha: float

    def expected_luminosity_density(self, h: float = DEFAULT_COSMO_H) -> float:
        """Return expected B-band luminosity density in L_sun_B / Mpc^3."""
        phi_star = self.phi_star_h3_mpc3 * (h ** 3)
        m_star = self.m_star_minus_5logh + 5.0 * np.log10(h)
        l_star_solar = 10.0 ** (0.4 * (SOLAR_ABS_MAG_B - m_star))
        # Total luminosity density integral: phi* * L* * Gamma(alpha + 2)
        return float(phi_star * l_star_solar * gamma_fn(self.alpha + 2.0))


# Primary calibration: Gehrels et al. (2016) / Dalya et al. (2022) GLADE+ B-band LF
# M_B* = -20.47 at h = 0.7 -> M_B* - 5 log10(h) = -19.70
GEHRELS_2016_LF = SchechterParams(
    name="Gehrels2016",
    phi_star_h3_mpc3=1.6e-2,
    m_star_minus_5logh=-19.70,
    alpha=-1.07,
)

# Secondary independent calibration: Norberg et al. (2002) / 2dFGRS b_J-band LF
NORBERG_2002_LF = SchechterParams(
    name="Norberg2002",
    phi_star_h3_mpc3=1.61e-2,
    m_star_minus_5logh=-19.66,
    alpha=-1.21,
)


def pixel_solid_angle_sr(nside: int = DEFAULT_NSIDE) -> float:
    """Return the solid angle in steradians of a single HEALPix pixel."""
    npix = 12 * (nside ** 2)
    return float((4.0 * np.pi) / npix)


def shell_pixel_volume_mpc3(
    d_inner_mpc: float,
    d_outer_mpc: float,
    nside: int = DEFAULT_NSIDE,
) -> float:
    """Return the volume (Mpc^3) of one HEALPix pixel within [d_inner, d_outer]."""
    if d_outer_mpc <= d_inner_mpc or d_inner_mpc < 0:
        raise ValueError(
            f"Invalid shell bounds [{d_inner_mpc}, {d_outer_mpc}] Mpc."
        )
    omega = pixel_solid_angle_sr(nside=nside)
    return float((omega / 3.0) * (d_outer_mpc ** 3 - d_inner_mpc ** 3))


def build_distance_shells(
    max_distance_mpc: float = DEFAULT_MAX_DISTANCE_MPC,
    shell_step_mpc: float = DEFAULT_SHELL_STEP_MPC,
) -> list[Tuple[float, float]]:
    """Build contiguous [d_inner, d_outer] shell intervals in Mpc."""
    edges = np.arange(0.0, max_distance_mpc + shell_step_mpc * 0.5, shell_step_mpc)
    return [(float(edges[i]), float(edges[i + 1])) for i in range(len(edges) - 1)]


def compute_completeness_surface_from_aggregates(
    agg_df: pd.DataFrame,
    nside: int = DEFAULT_NSIDE,
    max_distance_mpc: float = DEFAULT_MAX_DISTANCE_MPC,
    shell_step_mpc: float = DEFAULT_SHELL_STEP_MPC,
    primary_lf: SchechterParams = GEHRELS_2016_LF,
    secondary_lf: SchechterParams = NORBERG_2002_LF,
    cosmo_h: float = DEFAULT_COSMO_H,
    coarse_pool_below_mpc: float = REFERENCE_DISTANCE_MPC,
    coarse_nside: int = 16,
) -> pd.DataFrame:
    """
    Compute the full (NSIDE pixel x distance shell) completeness surface
    from pre-aggregated pixel/shell observed B-band luminosity sums.

    For shells with d_outer <= coarse_pool_below_mpc, luminosity density is
    pooled at `coarse_nside` (e.g. NSIDE=16) before projecting back to `nside`
    to suppress small-volume Poisson shot noise in the Local Volume.
    """
    npix = 12 * (nside ** 2)
    shells = build_distance_shells(max_distance_mpc, shell_step_mpc)
    n_shells = len(shells)

    rho_primary = primary_lf.expected_luminosity_density(h=cosmo_h)
    rho_secondary = secondary_lf.expected_luminosity_density(h=cosmo_h)

    shell_volumes = np.array(
        [shell_pixel_volume_mpc3(d0, d1, nside=nside) for d0, d1 in shells],
        dtype=np.float64,
    )

    obs_lum = np.zeros((npix, n_shells), dtype=np.float64)
    gal_cnt = np.zeros((npix, n_shells), dtype=np.int64)
    ext_cnt = np.zeros((npix, n_shells), dtype=np.int64)

    if not agg_df.empty:
        valid = agg_df[
            (agg_df["healpix_nside64"] >= 0)
            & (agg_df["healpix_nside64"] < npix)
            & (agg_df["shell_index"] >= 0)
            & (agg_df["shell_index"] < n_shells)
        ]
        pix_idx = valid["healpix_nside64"].to_numpy(dtype=np.int64)
        sh_idx = valid["shell_index"].to_numpy(dtype=np.int64)
        np.add.at(obs_lum, (pix_idx, sh_idx), valid["observed_lum_solar"].fillna(0.0).to_numpy(dtype=np.float64))
        if "galaxy_count" in valid.columns:
            np.add.at(gal_cnt, (pix_idx, sh_idx), valid["galaxy_count"].fillna(0).to_numpy(dtype=np.int64))
        if "extinction_galaxy_count" in valid.columns:
            np.add.at(ext_cnt, (pix_idx, sh_idx), valid["extinction_galaxy_count"].fillna(0).to_numpy(dtype=np.int64))

    hp = HEALPix(nside=nside, order="ring", frame="icrs")
    pixel_coords = hp.healpix_to_skycoord(np.arange(npix))

    obs_density = obs_lum / shell_volumes[None, :]
    if coarse_pool_below_mpc > 0 and nside > coarse_nside:
        hp_coarse = HEALPix(nside=coarse_nside, order="ring", frame="icrs")
        parent_pix = hp_coarse.skycoord_to_healpix(pixel_coords)
        coarse_npix = 12 * (coarse_nside ** 2)
        for s_idx, (_, d_outer) in enumerate(shells):
            if d_outer <= coarse_pool_below_mpc:
                coarse_lum = np.bincount(parent_pix, weights=obs_lum[:, s_idx], minlength=coarse_npix)
                coarse_vol = np.bincount(
                    parent_pix,
                    weights=np.full(npix, shell_volumes[s_idx], dtype=np.float64),
                    minlength=coarse_npix,
                )
                coarse_density = np.where(coarse_vol > 0, coarse_lum / coarse_vol, 0.0)
                obs_density[:, s_idx] = coarse_density[parent_pix]

    comp_primary = np.clip(obs_density / rho_primary, 0.0, 1.0)
    comp_secondary = np.clip(obs_density / rho_secondary, 0.0, 1.0)
    uncertainty = np.abs(comp_primary - comp_secondary)

    # Galactic plane pixels (|b| < 10 deg) get explicit uncertainty flag
    pixel_abs_gal_lat = np.abs(pixel_coords.galactic.b.deg)
    galactic_plane_pix = pixel_abs_gal_lat < 10.0

    high_uncertainty_flag = (
        (uncertainty > HIGH_UNCERTAINTY_THRESHOLD) | galactic_plane_pix[:, None]
    ).astype(np.int8)

    pix_grid, sh_grid = np.meshgrid(np.arange(npix), np.arange(n_shells), indexing="ij")
    d_inner_arr = np.array([shells[s][0] for s in range(n_shells)], dtype=np.float64)
    d_outer_arr = np.array([shells[s][1] for s in range(n_shells)], dtype=np.float64)
    d_mid_arr = 0.5 * (d_inner_arr + d_outer_arr)

    return pd.DataFrame(
        {
            "healpix_nside64": pix_grid.ravel(),
            "shell_index": sh_grid.ravel(),
            "d_inner_mpc": np.broadcast_to(d_inner_arr[None, :], (npix, n_shells)).ravel(),
            "d_outer_mpc": np.broadcast_to(d_outer_arr[None, :], (npix, n_shells)).ravel(),
            "d_mid_mpc": np.broadcast_to(d_mid_arr[None, :], (npix, n_shells)).ravel(),
            "observed_lum_solar": obs_lum.ravel(),
            "observed_density": obs_density.ravel(),
            "expected_density_primary": rho_primary,
            "expected_density_secondary": rho_secondary,
            "completeness_fraction": comp_primary.ravel(),
            "completeness_secondary": comp_secondary.ravel(),
            "completeness_uncertainty": uncertainty.ravel(),
            "high_completeness_uncertainty_flag": high_uncertainty_flag.ravel(),
            "galactic_plane_flag": np.broadcast_to(
                galactic_plane_pix[:, None].astype(np.int8), (npix, n_shells)
            ).ravel(),
            "galaxy_count": gal_cnt.ravel(),
            "extinction_galaxy_count": ext_cnt.ravel(),
        }
    )


def compute_completeness_surface_from_galaxies(
    galaxies_df: pd.DataFrame,
    nside: int = DEFAULT_NSIDE,
    max_distance_mpc: float = DEFAULT_MAX_DISTANCE_MPC,
    shell_step_mpc: float = DEFAULT_SHELL_STEP_MPC,
    primary_lf: SchechterParams = GEHRELS_2016_LF,
    secondary_lf: SchechterParams = NORBERG_2002_LF,
    cosmo_h: float = DEFAULT_COSMO_H,
    coarse_pool_below_mpc: float = REFERENCE_DISTANCE_MPC,
    coarse_nside: int = 16,
) -> pd.DataFrame:
    """Compute the completeness surface directly from a galaxy-level DataFrame."""
    required = {"healpix_nside64", "luminosity_distance_mpc", "b_band_luminosity_solar"}
    missing = required - set(galaxies_df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    df = galaxies_df.copy()
    valid = df[
        df["luminosity_distance_mpc"].notna()
        & (df["luminosity_distance_mpc"] >= 0)
        & (df["luminosity_distance_mpc"] < max_distance_mpc)
        & df["b_band_luminosity_solar"].notna()
        & (df["b_band_luminosity_solar"] > 0)
    ].copy()

    if valid.empty:
        agg_df = pd.DataFrame(
            columns=[
                "healpix_nside64",
                "shell_index",
                "observed_lum_solar",
                "galaxy_count",
                "extinction_galaxy_count",
            ]
        )
    else:
        valid["shell_index"] = np.floor(
            valid["luminosity_distance_mpc"].to_numpy() / shell_step_mpc
        ).astype(np.int64)
        if "extinction_flag" not in valid.columns:
            valid["extinction_flag"] = 0
        agg_df = (
            valid.groupby(["healpix_nside64", "shell_index"], as_index=False)
            .agg(
                observed_lum_solar=("b_band_luminosity_solar", "sum"),
                galaxy_count=("b_band_luminosity_solar", "count"),
                extinction_galaxy_count=("extinction_flag", "sum"),
            )
        )

    return compute_completeness_surface_from_aggregates(
        agg_df=agg_df,
        nside=nside,
        max_distance_mpc=max_distance_mpc,
        shell_step_mpc=shell_step_mpc,
        primary_lf=primary_lf,
        secondary_lf=secondary_lf,
        cosmo_h=cosmo_h,
        coarse_pool_below_mpc=coarse_pool_below_mpc,
        coarse_nside=coarse_nside,
    )


def interpolate_galaxy_completeness(
    distances_mpc: np.ndarray,
    healpix_nside64: np.ndarray,
    surface_df: pd.DataFrame,
    nside: int = DEFAULT_NSIDE,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Linearly interpolate (completeness_fraction, completeness_uncertainty,
    high_completeness_uncertainty_flag) for each galaxy across shell midpoints.
    Distances outside the shell midpoint range are clamped to the nearest boundary shell.
    """
    npix = 12 * (nside ** 2)
    shell_mids = np.sort(surface_df["d_mid_mpc"].unique())
    n_shells = len(shell_mids)

    ordered = surface_df.sort_values(["healpix_nside64", "d_mid_mpc"])
    comp_grid = ordered["completeness_fraction"].to_numpy(dtype=np.float64).reshape(npix, n_shells)
    unc_grid = ordered["completeness_uncertainty"].to_numpy(dtype=np.float64).reshape(npix, n_shells)
    gal_plane_pix = (
        ordered["galactic_plane_flag"]
        .to_numpy(dtype=np.int8)
        .reshape(npix, n_shells)[:, 0]
    )

    d = np.asarray(distances_mpc, dtype=np.float64)
    pix = np.asarray(healpix_nside64, dtype=np.int64)

    comp_out = np.full(len(d), np.nan, dtype=np.float64)
    unc_out = np.full(len(d), np.nan, dtype=np.float64)
    flag_out = np.zeros(len(d), dtype=np.int8)

    valid_mask = np.isfinite(d) & (d >= 0) & (pix >= 0) & (pix < npix)
    if not np.any(valid_mask):
        return comp_out, unc_out, flag_out

    dv = np.clip(d[valid_mask], shell_mids[0], shell_mids[-1])
    pv = pix[valid_mask]

    if n_shells == 1:
        comp_vals = comp_grid[pv, 0]
        unc_vals = unc_grid[pv, 0]
    else:
        hi = np.searchsorted(shell_mids, dv, side="right")
        hi = np.clip(hi, 1, n_shells - 1)
        lo = hi - 1
        denom = shell_mids[hi] - shell_mids[lo]
        w = np.where(denom > 0, (dv - shell_mids[lo]) / denom, 0.0)

        comp_vals = (1.0 - w) * comp_grid[pv, lo] + w * comp_grid[pv, hi]
        unc_vals = (1.0 - w) * unc_grid[pv, lo] + w * unc_grid[pv, hi]

    comp_vals = np.clip(comp_vals, 0.0, 1.0)
    flag_vals = ((unc_vals > HIGH_UNCERTAINTY_THRESHOLD) | (gal_plane_pix[pv] == 1)).astype(np.int8)

    comp_out[valid_mask] = comp_vals
    unc_out[valid_mask] = unc_vals
    flag_out[valid_mask] = flag_vals
    return comp_out, unc_out, flag_out


def fetch_aggregates_from_db(
    conn,
    max_distance_mpc: float = DEFAULT_MAX_DISTANCE_MPC,
    shell_step_mpc: float = DEFAULT_SHELL_STEP_MPC,
) -> pd.DataFrame:
    """Aggregate observed B-band luminosity inside PostgreSQL by NSIDE 64 pixel and shell."""
    query = """
        SELECT
            healpix_nside64,
            FLOOR(luminosity_distance_mpc / %s)::INT AS shell_index,
            COALESCE(SUM(b_band_luminosity_solar), 0.0) AS observed_lum_solar,
            COUNT(*) AS galaxy_count,
            COALESCE(SUM(extinction_flag), 0) AS extinction_galaxy_count
        FROM galaxy
        WHERE luminosity_distance_mpc IS NOT NULL
          AND luminosity_distance_mpc >= 0
          AND luminosity_distance_mpc < %s
          AND b_band_luminosity_missing = 0
          AND b_band_luminosity_solar IS NOT NULL
          AND b_band_luminosity_solar > 0
        GROUP BY healpix_nside64, FLOOR(luminosity_distance_mpc / %s)::INT;
    """
    return pd.read_sql_query(query, conn, params=(shell_step_mpc, max_distance_mpc, shell_step_mpc))


def persist_completeness_to_db(
    conn,
    surface_df: pd.DataFrame,
    shell_step_mpc: float = DEFAULT_SHELL_STEP_MPC,
    update_galaxy_rows: bool = True,
) -> Dict[str, int]:
    """
    Persist the completeness surface to `completeness_mask_surface` and optionally
    backfill `galaxy.completeness_fraction`, `completeness_uncertainty`, and
    `high_completeness_uncertainty_flag` via a SQL join on (healpix_nside64, shell).
    """
    import io

    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS completeness_mask_surface (
                healpix_nside64 INT4 NOT NULL,
                shell_index INT4 NOT NULL,
                d_inner_mpc DOUBLE PRECISION NOT NULL,
                d_outer_mpc DOUBLE PRECISION NOT NULL,
                d_mid_mpc DOUBLE PRECISION NOT NULL,
                completeness_fraction DOUBLE PRECISION NOT NULL,
                completeness_uncertainty DOUBLE PRECISION NOT NULL,
                high_completeness_uncertainty_flag INT2 NOT NULL,
                galactic_plane_flag INT2 NOT NULL,
                galaxy_count INT8 NOT NULL,
                PRIMARY KEY (healpix_nside64, shell_index)
            );
            TRUNCATE TABLE completeness_mask_surface;
            """
        )

        cols = [
            "healpix_nside64",
            "shell_index",
            "d_inner_mpc",
            "d_outer_mpc",
            "d_mid_mpc",
            "completeness_fraction",
            "completeness_uncertainty",
            "high_completeness_uncertainty_flag",
            "galactic_plane_flag",
            "galaxy_count",
        ]
        buf = io.StringIO()
        surface_df[cols].to_csv(buf, index=False, header=False, sep="\t")
        buf.seek(0)
        cur.copy_expert(
            f"COPY completeness_mask_surface ({', '.join(cols)}) FROM STDIN WITH CSV DELIMITER E'\\t'",
            buf,
        )

        updated_rows = 0
        if update_galaxy_rows:
            max_shell = int(surface_df["shell_index"].max())
            cur.execute(
                """
                UPDATE galaxy g
                SET
                    completeness_fraction = m.completeness_fraction,
                    completeness_uncertainty = m.completeness_uncertainty,
                    high_completeness_uncertainty_flag = m.high_completeness_uncertainty_flag
                FROM completeness_mask_surface m
                WHERE g.healpix_nside64 = m.healpix_nside64
                  AND LEAST(
                        GREATEST(FLOOR(COALESCE(g.luminosity_distance_mpc, 0.0) / %s)::INT, 0),
                        %s
                      ) = m.shell_index;
                """,
                (shell_step_mpc, max_shell),
            )
            updated_rows = cur.rowcount

    conn.commit()
    return {"surface_rows": len(surface_df), "galaxy_rows_updated": updated_rows}


def export_completeness_fits(
    surface_df: pd.DataFrame,
    output_path: Path | str,
    nside: int = DEFAULT_NSIDE,
) -> Path:
    """Export the 2D completeness surface (NSIDE 64 x distance shells) to a HEALPix FITS file."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    npix = 12 * (nside ** 2)
    ordered = surface_df.sort_values(["shell_index", "healpix_nside64"])
    n_shells = int(ordered["shell_index"].nunique())

    comp_cube = ordered["completeness_fraction"].to_numpy(dtype=np.float32).reshape(n_shells, npix)
    unc_cube = ordered["completeness_uncertainty"].to_numpy(dtype=np.float32).reshape(n_shells, npix)

    shells_meta = (
        ordered[["shell_index", "d_inner_mpc", "d_outer_mpc", "d_mid_mpc"]]
        .drop_duplicates()
        .sort_values("shell_index")
    )

    primary_hdu = fits.PrimaryHDU()
    primary_hdu.header["NSIDE"] = nside
    primary_hdu.header["ORDERING"] = "RING"
    primary_hdu.header["COORDSYS"] = "C"
    primary_hdu.header["NSHELLS"] = n_shells

    comp_hdu = fits.ImageHDU(data=comp_cube, name="COMPLETENESS")
    comp_hdu.header["NSIDE"] = nside
    comp_hdu.header["ORDERING"] = "RING"

    unc_hdu = fits.ImageHDU(data=unc_cube, name="UNCERTAINTY")
    unc_hdu.header["NSIDE"] = nside
    unc_hdu.header["ORDERING"] = "RING"

    shell_cols = [
        fits.Column(name="SHELL_INDEX", format="J", array=shells_meta["shell_index"].to_numpy()),
        fits.Column(name="D_INNER_MPC", format="D", array=shells_meta["d_inner_mpc"].to_numpy()),
        fits.Column(name="D_OUTER_MPC", format="D", array=shells_meta["d_outer_mpc"].to_numpy()),
        fits.Column(name="D_MID_MPC", format="D", array=shells_meta["d_mid_mpc"].to_numpy()),
    ]
    shells_hdu = fits.BinTableHDU.from_columns(shell_cols, name="SHELLS")

    hdul = fits.HDUList([primary_hdu, comp_hdu, unc_hdu, shells_hdu])
    hdul.writeto(out_path, overwrite=True)
    return out_path


def generate_completeness_heatmap(
    surface_df: pd.DataFrame,
    output_path: Path | str,
    target_d_outer_mpc: float = REFERENCE_DISTANCE_MPC,
    nside: int = DEFAULT_NSIDE,
) -> Path:
    """Save a Mollweide all-sky completeness heatmap for the reference distance shell."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    shells = surface_df["d_outer_mpc"].unique()
    chosen_outer = shells[np.argmin(np.abs(shells - target_d_outer_mpc))]
    slice_df = surface_df[surface_df["d_outer_mpc"] == chosen_outer].sort_values("healpix_nside64")

    hp = HEALPix(nside=nside, order="ring", frame="icrs")
    coords = hp.healpix_to_skycoord(slice_df["healpix_nside64"].to_numpy())
    ra_rad = coords.ra.wrap_at(180 * u.deg).radian
    dec_rad = coords.dec.radian

    fig = plt.figure(figsize=(12, 6))
    ax = fig.add_subplot(111, projection="mollweide")
    sc = ax.scatter(
        -ra_rad,
        dec_rad,
        c=slice_df["completeness_fraction"].to_numpy(),
        cmap="viridis",
        vmin=0.0,
        vmax=1.0,
        s=2,
        linewidths=0,
    )
    ax.grid(True, alpha=0.3)
    ax.set_title(
        f"GLADE+ B-Band Completeness Mask (NSIDE {nside}, Shell <= {chosen_outer:.0f} Mpc)"
    )
    cbar = fig.colorbar(sc, orientation="horizontal", pad=0.08, fraction=0.05)
    cbar.set_label("Completeness Fraction (Observed / Schechter Expected)")
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def summarize_completeness(surface_df: pd.DataFrame) -> Dict[str, object]:
    """Produce a JSON-serializable summary of completeness across distance shells."""
    by_shell = []
    for (d_in, d_out), grp in surface_df.groupby(["d_inner_mpc", "d_outer_mpc"]):
        high_lat = grp[grp["galactic_plane_flag"] == 0]
        gal_plane = grp[grp["galactic_plane_flag"] == 1]
        by_shell.append(
            {
                "d_inner_mpc": float(d_in),
                "d_outer_mpc": float(d_out),
                "mean_completeness": float(grp["completeness_fraction"].mean()),
                "median_completeness": float(grp["completeness_fraction"].median()),
                "high_lat_mean_completeness": float(high_lat["completeness_fraction"].mean()) if not high_lat.empty else 0.0,
                "galactic_plane_mean_completeness": float(gal_plane["completeness_fraction"].mean()) if not gal_plane.empty else 0.0,
                "mean_uncertainty": float(grp["completeness_uncertainty"].mean()),
                "high_uncertainty_pixel_fraction": float(grp["high_completeness_uncertainty_flag"].mean()),
                "total_galaxies": int(grp["galaxy_count"].sum()),
            }
        )
    return {
        "primary_lf": GEHRELS_2016_LF.name,
        "secondary_lf": NORBERG_2002_LF.name,
        "nside": DEFAULT_NSIDE,
        "shells": by_shell,
    }


def run_completeness_pipeline(
    output_dir: Path | str = Path("data/processed"),
    max_distance_mpc: float = DEFAULT_MAX_DISTANCE_MPC,
    shell_step_mpc: float = DEFAULT_SHELL_STEP_MPC,
    update_galaxy_rows: bool = True,
) -> Dict[str, object]:
    """End-to-end completeness computation against PostgreSQL warehouse."""
    from src.database.connection import get_db_connection, release_db_connection

    conn = get_db_connection()
    if conn is None:
        raise RuntimeError("Could not connect to PostgreSQL database.")

    try:
        agg_df = fetch_aggregates_from_db(
            conn,
            max_distance_mpc=max_distance_mpc,
            shell_step_mpc=shell_step_mpc,
        )
        surface_df = compute_completeness_surface_from_aggregates(
            agg_df,
            max_distance_mpc=max_distance_mpc,
            shell_step_mpc=shell_step_mpc,
        )
        db_stats = persist_completeness_to_db(
            conn,
            surface_df,
            shell_step_mpc=shell_step_mpc,
            update_galaxy_rows=update_galaxy_rows,
        )
    finally:
        release_db_connection(conn)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fits_path = export_completeness_fits(surface_df, out_dir / "completeness_mask_nside64.fits")
    heatmap_path = generate_completeness_heatmap(surface_df, out_dir / "completeness_sky_heatmap.png")
    summary = summarize_completeness(surface_df)
    summary["db_stats"] = db_stats
    summary["fits_path"] = str(fits_path)
    summary["heatmap_path"] = str(heatmap_path)

    report_path = out_dir / "completeness_summary.json"
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = run_completeness_pipeline()
    print(json.dumps(result, indent=2))
