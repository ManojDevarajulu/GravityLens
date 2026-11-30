"""Stage 2: 3D distance window filtering and Singer et al. (2016) volume probability density."""

from __future__ import annotations

from typing import Tuple

import numpy as np
import pandas as pd

MIN_EFFECTIVE_SIGMA_MPC = 1.0
DISTANCE_WINDOW_SIGMA = 3.0
MAX_CATALOG_DISTANCE_MPC = 1000.0
DEFAULT_PHOTOZ_REL_ERR = 0.05
DEFAULT_SPECZ_REL_ERR = 0.005


def estimate_galaxy_distance_sigma(df: pd.DataFrame) -> np.ndarray:
    """
    Compute 1-sigma galaxy luminosity distance uncertainty (Mpc).
    Uses catalog `luminosity_distance_err_mpc` when positive/finite; otherwise falls back
    to 5% for photometric redshifts ('p') and 0.5% for spectroscopic/other entries.
    """
    d_gal = df["luminosity_distance_mpc"].to_numpy(dtype=np.float64)
    if "luminosity_distance_err_mpc" in df.columns:
        raw_err = df["luminosity_distance_err_mpc"].to_numpy(dtype=np.float64)
    else:
        raw_err = np.full(len(df), np.nan, dtype=np.float64)

    if "redshift_type" in df.columns:
        is_photoz = (df["redshift_type"] == "p").to_numpy()
    else:
        is_photoz = np.zeros(len(df), dtype=bool)

    fallback = np.where(is_photoz, DEFAULT_PHOTOZ_REL_ERR, DEFAULT_SPECZ_REL_ERR) * np.maximum(d_gal, 0.0)
    valid_raw = np.isfinite(raw_err) & (raw_err > 0)
    return np.where(valid_raw, raw_err, fallback)


def compute_distance_likelihood(
    d_gal: np.ndarray,
    dist_mu: np.ndarray,
    dist_sigma: np.ndarray,
    dist_norm: np.ndarray,
    sigma_gal: np.ndarray | None = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Distance term of the probability per unit volume (Singer et al. 2016):
        score = DISTNORM * N(d | mu, sigma_eff)        [Mpc^-3 once multiplied by sky probability / area]
    There is deliberately no d^2 factor: that belongs to the distance density p(d | n), not to dP/dV.
    sigma_eff adds the galaxy's own distance error in quadrature. Invalid pixels score zero.
    Returns (distance_likelihood_score, sigma_eff).
    """
    if sigma_gal is None:
        sigma_gal = np.zeros_like(d_gal)

    sigma_eff = np.sqrt(np.maximum(dist_sigma, 0.0) ** 2 + np.maximum(sigma_gal, 0.0) ** 2)
    sigma_eff = np.maximum(sigma_eff, MIN_EFFECTIVE_SIGMA_MPC)

    z_score = (d_gal - dist_mu) / sigma_eff
    gaussian = np.exp(-0.5 * (z_score ** 2)) / (np.sqrt(2.0 * np.pi) * sigma_eff)
    likelihood = dist_norm * gaussian
    likelihood = np.where(np.isfinite(likelihood) & (likelihood >= 0.0), likelihood, 0.0)
    return likelihood, sigma_eff


def apply_distance_filter(
    candidates_df: pd.DataFrame,
    n_sigma: float = DISTANCE_WINDOW_SIGMA,
    max_distance_mpc: float = MAX_CATALOG_DISTANCE_MPC,
) -> pd.DataFrame:
    """Filter spatial candidates to |d_L - mu| <= n_sigma * sigma_eff and attach distance likelihood."""
    if candidates_df.empty:
        out = candidates_df.copy()
        out["distance_likelihood_score"] = np.nan
        return out

    df = candidates_df.copy()
    d_gal = df["luminosity_distance_mpc"].to_numpy(dtype=np.float64)
    dist_mu = df["dist_mu"].to_numpy(dtype=np.float64)
    dist_sigma = df["dist_sigma"].to_numpy(dtype=np.float64)
    dist_norm = df["dist_norm"].to_numpy(dtype=np.float64)

    sigma_gal = estimate_galaxy_distance_sigma(df)
    likelihood, sigma_eff = compute_distance_likelihood(
        d_gal=d_gal,
        dist_mu=dist_mu,
        dist_sigma=dist_sigma,
        dist_norm=dist_norm,
        sigma_gal=sigma_gal,
    )

    # mu may legitimately be negative; LVK marks invalid pixels with mu = inf and DISTNORM = 0.
    valid_posterior = (
        np.isfinite(dist_mu)
        & np.isfinite(dist_sigma)
        & (dist_sigma > 0)
        & np.isfinite(dist_norm)
        & (dist_norm > 0)
    )
    in_bounds = np.isfinite(d_gal) & (d_gal > 0.0) & (d_gal <= max_distance_mpc)
    in_window = valid_posterior & (np.abs(d_gal - dist_mu) <= n_sigma * sigma_eff)
    keep = in_bounds & in_window

    df["distance_likelihood_score"] = likelihood
    return df[keep].reset_index(drop=True)
