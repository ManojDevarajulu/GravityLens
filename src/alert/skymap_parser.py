"""LVK BAYESTAR/Bilby HEALPix sky map parser supporting NUNIQ MOC and flat RING/NESTED FITS."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import time
from typing import Dict, Optional, Tuple

from astropy.io import fits
from astropy_healpix import HEALPix
import numpy as np
import pandas as pd
import requests

TARGET_NSIDE = 512
TARGET_ORDER = 9  # 2**9 = 512
MAX_CACHE_FILES = 100
SR_TO_DEG2 = (180.0 / np.pi) ** 2


@dataclass
class ParsedSkyMap:
    """Decoded sky map credible-region table projected to NSIDE=512 RING pixels."""

    skymap_nside: int
    ordering: str
    distance_mode_mpc: float
    distance_sigma_mpc: float
    localization_area_a90_deg2: float
    localization_area_a95_deg2: float
    pixels_df: pd.DataFrame
    credible_level_used: float = 0.99


def decode_nuniq(uniq: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Decode NUNIQ pixel IDs into (order, nside, nested_ipix)."""
    uniq_arr = np.asarray(uniq, dtype=np.int64)
    order = (np.floor(np.log2(uniq_arr // 4)) // 2).astype(np.int64)
    nside = np.left_shift(1, order)
    ipix_nest = uniq_arr - 4 * np.left_shift(1, 2 * order)
    return order, nside, ipix_nest


def _compute_credible_areas(
    prob: np.ndarray,
    pixel_area_deg2: np.ndarray,
) -> Tuple[np.ndarray, float, float, np.ndarray, np.ndarray]:
    """Sort pixels by descending probability density and compute A90, A95, and credible masks."""
    density = prob / np.maximum(pixel_area_deg2, 1e-18)
    sort_idx = np.argsort(density)[::-1]
    cum_prob = np.cumsum(prob[sort_idx])

    idx_90 = min(int(np.searchsorted(cum_prob, 0.90, side="left")) + 1, len(sort_idx))
    idx_95 = min(int(np.searchsorted(cum_prob, 0.95, side="left")) + 1, len(sort_idx))
    idx_99 = min(int(np.searchsorted(cum_prob, 0.99, side="left")) + 1, len(sort_idx))

    a90 = float(np.sum(pixel_area_deg2[sort_idx[:idx_90]]))
    a95 = float(np.sum(pixel_area_deg2[sort_idx[:idx_95]]))
    return sort_idx, a90, a95, sort_idx[:idx_90], sort_idx[:idx_99]


def _project_nested_cells_to_nside512_ring(
    orders: np.ndarray,
    ipix_nest: np.ndarray,
    prob: np.ndarray,
    prob_density_sr: np.ndarray,
    dist_mu: np.ndarray,
    dist_sigma: np.ndarray,
    dist_norm: np.ndarray,
    in_90: np.ndarray,
) -> pd.DataFrame:
    """Project arbitrary-order NESTED cells onto target NSIDE=512 RING pixels."""
    hp512 = HEALPix(nside=TARGET_NSIDE, order="ring", frame="icrs")

    # Separate cells into coarse/exact (order <= 9) and fine (order > 9)
    coarse_mask = orders <= TARGET_ORDER
    fine_mask = ~coarse_mask

    nest_ids: list[np.ndarray] = []
    probs: list[np.ndarray] = []
    dens: list[np.ndarray] = []
    mus: list[np.ndarray] = []
    sigs: list[np.ndarray] = []
    norms: list[np.ndarray] = []
    flags90: list[np.ndarray] = []

    if np.any(coarse_mask):
        c_orders = orders[coarse_mask]
        c_ipix = ipix_nest[coarse_mask]
        c_prob = prob[coarse_mask]
        c_dens = prob_density_sr[coarse_mask]
        c_mu = dist_mu[coarse_mask]
        c_sig = dist_sigma[coarse_mask]
        c_norm = dist_norm[coarse_mask]
        c_f90 = in_90[coarse_mask]

        for ord_val in np.unique(c_orders):
            m = c_orders == ord_val
            factor = 4 ** int(TARGET_ORDER - ord_val)
            base_ipix = c_ipix[m] * factor
            if factor == 1:
                sub_ipix = base_ipix
            else:
                offsets = np.arange(factor, dtype=np.int64)
                sub_ipix = (base_ipix[:, None] + offsets[None, :]).ravel()

            nest_ids.append(sub_ipix)
            probs.append(np.repeat(c_prob[m] / factor, factor))
            dens.append(np.repeat(c_dens[m], factor))
            mus.append(np.repeat(c_mu[m], factor))
            sigs.append(np.repeat(c_sig[m], factor))
            norms.append(np.repeat(c_norm[m], factor))
            flags90.append(np.repeat(c_f90[m], factor))

    if np.any(fine_mask):
        f_orders = orders[fine_mask]
        f_ipix = ipix_nest[fine_mask]
        shifts = 2 * (f_orders - TARGET_ORDER)
        parent_512 = np.right_shift(f_ipix, shifts)

        valid_dist = np.isfinite(dist_mu[fine_mask]) & np.isfinite(dist_sigma[fine_mask]) & (dist_sigma[fine_mask] > 0)
        f_prob = prob[fine_mask]
        f_w = np.where(valid_dist, f_prob, 0.0)

        fine_df = pd.DataFrame(
            {
                "nest_512": parent_512,
                "prob": f_prob,
                "prob_density_sr": prob_density_sr[fine_mask] * f_prob,
                "w_mu": f_w * np.where(valid_dist, dist_mu[fine_mask], 0.0),
                "w_sig": f_w * np.where(valid_dist, dist_sigma[fine_mask], 0.0),
                "w_norm": f_w * np.where(valid_dist & np.isfinite(dist_norm[fine_mask]), dist_norm[fine_mask], 0.0),
                "w": f_w,
                "in_90": in_90[fine_mask].astype(np.int8),
            }
        )
        grouped = fine_df.groupby("nest_512", as_index=False).sum()
        p_sum = np.maximum(grouped["prob"].to_numpy(), 1e-30)
        w_sum = grouped["w"].to_numpy()

        nest_ids.append(grouped["nest_512"].to_numpy(dtype=np.int64))
        probs.append(grouped["prob"].to_numpy(dtype=np.float64))
        dens.append(grouped["prob_density_sr"].to_numpy(dtype=np.float64) / p_sum)
        mus.append(np.where(w_sum > 0, grouped["w_mu"].to_numpy() / np.maximum(w_sum, 1e-30), np.nan))
        sigs.append(np.where(w_sum > 0, grouped["w_sig"].to_numpy() / np.maximum(w_sum, 1e-30), np.nan))
        norms.append(np.where(w_sum > 0, grouped["w_norm"].to_numpy() / np.maximum(w_sum, 1e-30), np.nan))
        flags90.append((grouped["in_90"].to_numpy() > 0).astype(bool))

    all_nest = np.concatenate(nest_ids)
    all_ring = hp512.nested_to_ring(all_nest)

    df = pd.DataFrame(
        {
            "healpix_nside512": all_ring.astype(np.int64),
            "gw_pixel_probability": np.concatenate(probs),
            "prob_density_sr": np.concatenate(dens),
            "dist_mu": np.concatenate(mus),
            "dist_sigma": np.concatenate(sigs),
            "dist_norm": np.concatenate(norms),
            "in_90_region": np.concatenate(flags90).astype(bool),
        }
    )
    # Deduplicate if coarse and fine cells projected into the same NSIDE=512 pixel
    if df["healpix_nside512"].duplicated().any():
        df = df.sort_values("gw_pixel_probability", ascending=False).drop_duplicates("healpix_nside512")

    return df.sort_values("gw_pixel_probability", ascending=False).reset_index(drop=True)


def parse_skymap_hdul(hdul: fits.HDUList) -> ParsedSkyMap:
    """Parse an open BAYESTAR/Bilby FITS HDUList (NUNIQ MOC or flat HEALPix)."""
    hdu = hdul[1]
    data = hdu.data
    header = hdu.header
    cols = set(hdu.columns.names)
    ordering = str(header.get("ORDERING", "RING")).upper()

    if ordering == "NUNIQ" or "UNIQ" in cols:
        orders, nsides, ipix_nest = decode_nuniq(data["UNIQ"])
        pixel_area_sr = (4.0 * np.pi) / (12.0 * (nsides.astype(np.float64) ** 2))
        prob_density_sr = np.asarray(data["PROBDENSITY"], dtype=np.float64)
        prob = prob_density_sr * pixel_area_sr
        prob_sum = float(np.sum(prob))
        if prob_sum > 0:
            prob = prob / prob_sum
            prob_density_sr = prob / pixel_area_sr

        skymap_nside = int(np.max(nsides))
        pixel_area_deg2 = pixel_area_sr * SR_TO_DEG2
    else:
        skymap_nside = int(header.get("NSIDE") or round((len(data) / 12) ** 0.5))
        order_val = int(round(np.log2(skymap_nside)))
        npix = len(data)
        prob = np.asarray(data["PROB"], dtype=np.float64)
        prob_sum = float(np.sum(prob))
        if prob_sum > 0:
            prob = prob / prob_sum

        pixel_area_sr_scalar = (4.0 * np.pi) / npix
        pixel_area_sr = np.full(npix, pixel_area_sr_scalar, dtype=np.float64)
        pixel_area_deg2 = pixel_area_sr * SR_TO_DEG2
        prob_density_sr = prob / pixel_area_sr_scalar
        orders = np.full(npix, order_val, dtype=np.int64)

        hp_native = HEALPix(nside=skymap_nside, order="ring" if ordering == "RING" else "nested", frame="icrs")
        if ordering == "RING":
            ipix_nest = hp_native.ring_to_nested(np.arange(npix, dtype=np.int64))
        else:
            ipix_nest = np.arange(npix, dtype=np.int64)

    missing = {"DISTMU", "DISTSIGMA", "DISTNORM"} - cols
    if missing:
        raise ValueError(
            f"Sky map has no 3D distance information (missing {', '.join(sorted(missing))}); "
            "a 3D crossmatch is not possible."
        )
    dist_mu = np.asarray(data["DISTMU"], dtype=np.float64)
    dist_sigma = np.asarray(data["DISTSIGMA"], dtype=np.float64)
    dist_norm = np.asarray(data["DISTNORM"], dtype=np.float64)

    sort_idx, a90_deg2, a95_deg2, idx90, idx99 = _compute_credible_areas(prob, pixel_area_deg2)

    in_90_full = np.zeros(len(prob), dtype=bool)
    in_90_full[idx90] = True

    # Distance summary parameters matching Data Dictionary definitions
    peak_idx = int(sort_idx[0])
    peak_mu = dist_mu[peak_idx]
    if np.isfinite(peak_mu) and peak_mu > 0:
        distance_mode_mpc = float(peak_mu)
    elif "DISTMEAN" in header:
        distance_mode_mpc = float(header["DISTMEAN"])
    else:
        raise ValueError("Sky map has no usable distance at its peak pixel and no DISTMEAN header.")
    sig90 = dist_sigma[idx90]
    valid_sig90 = sig90[np.isfinite(sig90) & (sig90 > 0)]
    if len(valid_sig90) > 0:
        distance_sigma_mpc = float(np.median(valid_sig90))
    elif "DISTSTD" in header:
        distance_sigma_mpc = float(header["DISTSTD"])
    else:
        raise ValueError("Sky map has no usable distance uncertainty and no DISTSTD header.")

    pixels_df = _project_nested_cells_to_nside512_ring(
        orders=orders[idx99],
        ipix_nest=ipix_nest[idx99],
        prob=prob[idx99],
        prob_density_sr=prob_density_sr[idx99],
        dist_mu=dist_mu[idx99],
        dist_sigma=dist_sigma[idx99],
        dist_norm=dist_norm[idx99],
        in_90=in_90_full[idx99],
    )

    return ParsedSkyMap(
        skymap_nside=skymap_nside,
        ordering=ordering,
        distance_mode_mpc=distance_mode_mpc,
        distance_sigma_mpc=distance_sigma_mpc,
        localization_area_a90_deg2=a90_deg2,
        localization_area_a95_deg2=a95_deg2,
        pixels_df=pixels_df,
        credible_level_used=0.99,
    )


def _prune_cache(cache_dir: Path, max_files: int = MAX_CACHE_FILES) -> None:
    files = sorted(cache_dir.glob("*.fits*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in files[max_files:]:
        stale.unlink(missing_ok=True)


def fetch_skymap_with_cache(
    url: str,
    cache_dir: Path = Path("data/raw/skymaps/cache"),
    max_wait_seconds: float = 30.0,
) -> Path:
    """Download a FITS sky map with exponential backoff and 100-file local LRU cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    suffix = ".multiorder.fits" if "multiorder" in url else ".fits.gz"
    cached_path = cache_dir / f"{digest}{suffix}"
    if cached_path.exists() and cached_path.stat().st_size > 0:
        return cached_path

    deadline = time.monotonic() + max_wait_seconds
    backoff = 1.0
    last_exc: Optional[Exception] = None

    while True:
        try:
            resp = requests.get(url, timeout=min(15.0, max(1.0, deadline - time.monotonic())))
            resp.raise_for_status()
            cached_path.write_bytes(resp.content)
            _prune_cache(cache_dir)
            return cached_path
        except requests.RequestException as exc:
            last_exc = exc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(f"Failed to retrieve sky map from {url}: {last_exc}") from exc
            time.sleep(min(backoff, remaining))
            backoff *= 2.0


def load_skymap(
    skymap_bytes: Optional[bytes] = None,
    file_path: Optional[Path | str] = None,
    url: Optional[str] = None,
    cache_dir: Path = Path("data/raw/skymaps/cache"),
) -> Tuple[ParsedSkyMap, str]:
    """Load and parse a sky map from raw bytes, a local FITS path, or a remote URL."""
    if skymap_bytes is not None:
        with fits.open(io.BytesIO(skymap_bytes)) as hdul:
            return parse_skymap_hdul(hdul), "in_memory_skymap"

    if file_path is not None:
        resolved = Path(file_path)
        with fits.open(resolved) as hdul:
            return parse_skymap_hdul(hdul), str(resolved)

    if url is not None:
        cached = fetch_skymap_with_cache(url, cache_dir=cache_dir)
        with fits.open(cached) as hdul:
            return parse_skymap_hdul(hdul), str(cached)

    raise ValueError("Provide one of skymap_bytes, file_path, or url.")
