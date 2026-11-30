"""Assemble candidate-level tabular features after 3D spatial-distance crossmatching."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


def _radec_to_unit_xyz(ra_deg: np.ndarray, dec_deg: np.ndarray) -> np.ndarray:
    ra_rad = np.radians(ra_deg)
    dec_rad = np.radians(dec_deg)
    cos_dec = np.cos(dec_rad)
    return np.column_stack(
        (
            cos_dec * np.cos(ra_rad),
            cos_dec * np.sin(ra_rad),
            np.sin(dec_rad),
        )
    )


def compute_local_galaxy_number_density(
    ra_deg: np.ndarray,
    dec_deg: np.ndarray,
    distance_mode_mpc: float,
    radius_mpc: float = 1.0,
) -> np.ndarray:
    """
    Compute projected neighbor density (galaxies / Mpc^2) within a projected radius
    of `radius_mpc` at `distance_mode_mpc` using a 3D unit-sphere cKDTree.
    """
    n = len(ra_deg)
    if n == 0:
        return np.array([], dtype=np.float64)
    if n == 1 or distance_mode_mpc <= 0:
        return np.zeros(n, dtype=np.float64)

    theta_rad = min(np.pi / 2.0, radius_mpc / float(distance_mode_mpc))
    chord_radius = 2.0 * np.sin(0.5 * theta_rad)
    area_mpc2 = np.pi * (radius_mpc ** 2)

    xyz = _radec_to_unit_xyz(ra_deg, dec_deg)
    tree = cKDTree(xyz)
    neighbor_counts = tree.query_ball_point(xyz, r=chord_radius, return_length=True) - 1
    return np.maximum(neighbor_counts, 0).astype(np.float64) / area_mpc2


def assemble_candidate_features(
    df: pd.DataFrame,
    distance_mode_mpc: float,
) -> pd.DataFrame:
    """Attach Phase 2 candidate features required by downstream Phase 3+ models."""
    if df.empty:
        out = df.copy()
        for col in (
            "joint_localization_score",
            "luminosity_dominance",
            "distance_ratio",
            "local_galaxy_number_density",
        ):
            out[col] = np.nan
        return out

    out = df.copy()
    out["joint_localization_score"] = (
        out["gw_pixel_probability"].to_numpy(dtype=np.float64)
        * out["distance_likelihood_score"].to_numpy(dtype=np.float64)
    )

    lum = out["b_band_luminosity_solar"].fillna(0.0).clip(lower=0.0)
    tile_lum_sum = lum.groupby(out["healpix_nside64"]).transform("sum")
    out["luminosity_dominance"] = np.where(tile_lum_sum > 0, lum / tile_lum_sum, 0.0)

    ref_dist = max(float(distance_mode_mpc), 1e-6)
    out["distance_ratio"] = out["luminosity_distance_mpc"].to_numpy(dtype=np.float64) / ref_dist

    out["local_galaxy_number_density"] = compute_local_galaxy_number_density(
        out["ra"].to_numpy(dtype=np.float64),
        out["dec"].to_numpy(dtype=np.float64),
        distance_mode_mpc=ref_dist,
    )
    return out
