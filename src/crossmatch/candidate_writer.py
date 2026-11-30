"""Bulk persistence of crossmatched GW candidate galaxies to PostgreSQL."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Optional

import pandas as pd

CANDIDATE_DB_COLUMNS = [
    "event_id",
    "galaxy_id",
    "gw_pixel_probability",
    "distance_likelihood_score",
    "joint_localization_score",
    "luminosity_dominance",
    "distance_ratio",
    "local_galaxy_number_density",
]


def write_candidates(
    conn,
    event_id: str,
    candidates_df: pd.DataFrame,
    export_parquet_path: Optional[Path | str] = None,
) -> int:
    """Persist candidate rows for `event_id` idempotently using PostgreSQL COPY."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM candidate WHERE event_id = %s;", (event_id,))
        if candidates_df.empty:
            conn.commit()
            return 0

        upload_df = candidates_df[
            [
                "galaxy_id",
                "gw_pixel_probability",
                "distance_likelihood_score",
                "joint_localization_score",
                "luminosity_dominance",
                "distance_ratio",
                "local_galaxy_number_density",
            ]
        ].copy()
        upload_df.insert(0, "event_id", event_id)
        upload_df["galaxy_id"] = upload_df["galaxy_id"].astype("Int64")

        buf = io.StringIO()
        upload_df[CANDIDATE_DB_COLUMNS].to_csv(buf, index=False, header=False, sep="\t", na_rep="\\N")
        buf.seek(0)
        copy_sql = f"COPY candidate ({', '.join(CANDIDATE_DB_COLUMNS)}) FROM STDIN WITH CSV DELIMITER E'\\t' NULL '\\N'"
        cur.copy_expert(copy_sql, buf)

    conn.commit()

    if export_parquet_path is not None:
        out_path = Path(export_parquet_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        candidates_df.to_parquet(out_path, index=False)

    return len(candidates_df)
