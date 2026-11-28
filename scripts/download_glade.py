"""Download the GLADE+ catalog from ELTE or fall back to Harvard VizieR (VII/291/gladep)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import requests
from tqdm import tqdm

from src.ingestion.ingest_glade import glade_columns

DEFAULT_GLADE_URL = "http://elysium.elte.hu/~dalyag/GLADE+.txt"
VIZIER_ASU_URL = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"

# VizieR column names requested from VII/291/gladep -> GLADE+.txt column names
VIZIER_TO_GLADE_COL: Dict[str, str] = {
    "GLADE+": "GLADE_no",
    "PGC": "PGC_no",
    "GWGC": "GWGC_name",
    "HyperLEDA": "HyperLEDA_name",
    "2MASS": "2MASS_name",
    "WISExSCOS": "WISExSCOS_name",
    "SDSS-DR16Q": "SDSS_DR16Q_name",
    "Type": "object_type",
    "RAJ2000": "RA",
    "DEJ2000": "dec",
    "Bmag": "m_B",
    "e_Bmag": "m_B_err",
    "f_Bmag": "B_flag",
    "BMAG": "M_B",
    "zhelio": "z_helio",
    "zcmb": "z_CMB",
    "f_zcmb": "z_flag",
    "dL": "d_L",
    "e_dL": "d_L_err",
    "f_dL": "dist_flag",
}

VIZIER_OUT_FIELDS = [
    "GLADE+",
    "PGC",
    "GWGC",
    "HyperLEDA",
    "2MASS",
    "WISExSCOS",
    "SDSS-DR16Q",
    "Type",
    "RAJ2000",
    "DEJ2000",
    "Bmag",
    "e_Bmag",
    "f_Bmag",
    "BMAG",
    "zhelio",
    "zcmb",
    "f_zcmb",
    "dL",
    "e_dL",
    "f_dL",
]

# Mutually exclusive distance shards covering all galaxies within d_L <= 1000 Mpc
# plus galaxies missing d_L whose distances will be computed or imputed during ingestion.
VIZIER_SHARDS: List[tuple[str, Dict[str, str]]] = [
    ("dL_0_200", {"Type": "G", "dL": "<=200"}),
    ("dL_200_400", {"Type": "G", "dL": ">200 & <=400"}),
    ("dL_400_600", {"Type": "G", "dL": ">400 & <=600"}),
    ("dL_600_800", {"Type": "G", "dL": ">600 & <=800"}),
    ("dL_800_1000", {"Type": "G", "dL": ">800 & <=1000"}),
    ("dL_null_z_pos", {"Type": "G", "dL": "=", "zhelio": ">0 & <=0.25"}),
    ("dL_null_z_neg", {"Type": "G", "dL": "=", "zhelio": "<0"}),
]

_GLADE_COL_INDEX = {name: idx for idx, name in enumerate(glade_columns)}


def format_vizier_row_to_glade_line(
    header_cols: List[str],
    raw_fields: List[str],
) -> Optional[str]:
    """Convert a single VizieR TSV data row into a 40-column space-delimited GLADE+.txt line."""
    if len(raw_fields) != len(header_cols):
        return None

    out = ["null"] * len(glade_columns)
    for viz_name, raw_val in zip(header_cols, raw_fields):
        glade_col = VIZIER_TO_GLADE_COL.get(viz_name)
        if glade_col is None:
            continue
        cleaned = raw_val.strip()
        if not cleaned or cleaned == "-":
            continue
        # Ensure space-separated ingestion never splits on an internal space
        out[_GLADE_COL_INDEX[glade_col]] = cleaned.replace(" ", "_")

    return " ".join(out)


def _download_direct(url: str, target_path: Path, chunk_bytes: int = 1024 * 1024) -> Path:
    tmp_path = target_path.with_suffix(".txt.part")
    with requests.get(url, stream=True, timeout=30) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("Content-Length", 0))
        with tmp_path.open("wb") as fh, tqdm(
            total=total or None, unit="B", unit_scale=True, desc="GLADE+.txt"
        ) as pbar:
            for chunk in resp.iter_content(chunk_size=chunk_bytes):
                if chunk:
                    fh.write(chunk)
                    pbar.update(len(chunk))
    tmp_path.replace(target_path)
    return target_path


def _stream_vizier_shard(
    shard_name: str,
    filters: Dict[str, str],
    out_fh,
    timeout: int = 120,
) -> int:
    params = {
        "-source": "VII/291/gladep",
        "-out": ",".join(VIZIER_OUT_FIELDS),
        "-out.max": "unlimited",
        **filters,
    }
    header_cols: Optional[List[str]] = None
    skip_next_units_or_rule = 0
    rows_written = 0

    with requests.get(VIZIER_ASU_URL, params=params, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        for raw_line in resp.iter_lines(decode_unicode=True):
            if raw_line is None:
                continue
            line = raw_line.rstrip("\r\n")
            if not line or line.startswith("#"):
                continue

            if header_cols is None:
                header_cols = [c.strip() for c in line.split("\t")]
                skip_next_units_or_rule = 2  # VizieR prints units line then dashed separator line
                continue

            if skip_next_units_or_rule > 0:
                skip_next_units_or_rule -= 1
                continue

            glade_line = format_vizier_row_to_glade_line(header_cols, line.split("\t"))
            if glade_line is not None:
                out_fh.write(glade_line + "\n")
                rows_written += 1

    print(f"  Shard {shard_name:<14} -> {rows_written:,} rows")
    return rows_written


def _download_from_vizier(target_path: Path, shards: Iterable[tuple[str, Dict[str, str]]] = VIZIER_SHARDS) -> Path:
    tmp_path = target_path.with_suffix(".txt.part")
    total_rows = 0
    print(f"Downloading GLADE+ subset (d_L <= 1000 Mpc + null-dL z<=0.25) from {VIZIER_ASU_URL}...")
    with tmp_path.open("w", encoding="utf-8", buffering=1024 * 1024) as out_fh:
        for shard_name, filters in shards:
            total_rows += _stream_vizier_shard(shard_name, filters, out_fh)
    tmp_path.replace(target_path)
    print(f"Saved {total_rows:,} rows to {target_path} ({target_path.stat().st_size:,} bytes).")
    return target_path


def download_glade(
    url: str | None = None,
    dest: Path | None = None,
    source: str = "auto",
) -> Path:
    """Download GLADE+.txt via direct URL or Harvard VizieR fallback."""
    target_url = url or os.getenv("GLADE_URL", DEFAULT_GLADE_URL)
    target_path = dest or Path(os.getenv("GLADE_PATH", "data/raw/GLADE+.txt"))
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists() and target_path.stat().st_size > 0:
        print(f"GLADE+ already present at {target_path} ({target_path.stat().st_size:,} bytes).")
        return target_path

    if source == "vizier":
        return _download_from_vizier(target_path)

    try:
        return _download_direct(target_url, target_path)
    except requests.RequestException as exc:
        if source == "direct":
            raise
        print(f"Direct GLADE+ download failed ({exc}); falling back to Harvard VizieR...")
        return _download_from_vizier(target_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download GLADE+ catalog.")
    parser.add_argument("--source", choices=["auto", "direct", "vizier"], default="auto")
    args = parser.parse_args()
    download_glade(source=args.source)
