"""End-to-end Phase 2 crossmatch & latency profiling on real LVK GraceDB sky maps."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any, Dict, List

from src.alert.skymap_parser import load_skymap
from src.alert.voevent_parser import parse_alert
from src.crossmatch.candidate_writer import write_candidates
from src.crossmatch.distance_filter import apply_distance_filter
from src.crossmatch.feature_assembler import assemble_candidate_features
from src.crossmatch.spatial_filter import query_spatial_candidates
from src.database.connection import get_db_connection, release_db_connection
from src.database.event_store import record_crossmatch, update_event_status, upsert_event

DEFAULT_BENCHMARKS = [
    {
        "superevent_id": "S230529ay",
        "alert_type": "INITIAL",
        "time_created": "2023-05-29T18:15:00Z",
        "event": {
            "significant": True,
            "classification": {"BNS": 0.0, "NSBH": 0.62, "BBH": 0.0, "Terrestrial": 0.38},
        },
        "skymap_path": "data/raw/skymaps/S230529ay.multiorder.fits",
    },
    {
        "superevent_id": "S190425z",
        "alert_type": "INITIAL",
        "time_created": "2019-04-25T08:18:05Z",
        "event": {
            "significant": True,
            "classification": {"BNS": 0.99, "NSBH": 0.0, "BBH": 0.0, "Terrestrial": 0.01},
        },
        "skymap_path": "data/raw/skymaps/S190425z.fits.gz",
    },
]


def profile_event(conn, spec: Dict[str, Any], persist: bool = True) -> Dict[str, Any]:
    """Run and profile every Phase 2 stage for a single GW event sky map."""
    t_total_0 = time.perf_counter()

    t0 = time.perf_counter()
    alert = parse_alert(spec)
    skymap, resolved_path = load_skymap(file_path=spec["skymap_path"])
    t_parse = time.perf_counter() - t0

    if persist:
        upsert_event(
            conn=conn,
            alert=alert,
            skymap_file_path=resolved_path,
            skymap_nside=skymap.skymap_nside,
            distance_mode_mpc=skymap.distance_mode_mpc,
            distance_sigma_mpc=skymap.distance_sigma_mpc,
            localization_area_a90_deg2=skymap.localization_area_a90_deg2,
            localization_area_a95_deg2=skymap.localization_area_a95_deg2,
            pipeline_status="processing",
        )

    t1 = time.perf_counter()
    spatial = query_spatial_candidates(conn, skymap.pixels_df)
    t_spatial = time.perf_counter() - t1

    t2 = time.perf_counter()
    dist_df = apply_distance_filter(spatial.candidates)
    t_dist = time.perf_counter() - t2

    t3 = time.perf_counter()
    cand_df = assemble_candidate_features(dist_df, distance_mode_mpc=skymap.distance_mode_mpc)
    t_features = time.perf_counter() - t3

    t4 = time.perf_counter()
    rows_written = 0
    if persist:
        rows_written = write_candidates(conn, alert.event_id, cand_df)
        record_crossmatch(conn, alert.event_id, spatial.credible_level_used, spatial.matched_count)
        update_event_status(conn, alert.event_id, "complete")
    t_write = time.perf_counter() - t4

    total_sec = time.perf_counter() - t_total_0
    return {
        "event_id": alert.event_id,
        "ordering": skymap.ordering,
        "native_nside": skymap.skymap_nside,
        "a90_deg2": round(skymap.localization_area_a90_deg2, 2),
        "a95_deg2": round(skymap.localization_area_a95_deg2, 2),
        "distance_mode_mpc": round(skymap.distance_mode_mpc, 2),
        "distance_sigma_mpc": round(skymap.distance_sigma_mpc, 2),
        "credible_level_used": spatial.credible_level_used,
        "nside512_query_pixels": len(skymap.pixels_df),
        "matched_candidates": spatial.matched_count,
        "truncated": spatial.truncated,
        "final_candidates": len(cand_df),
        "rows_written": rows_written,
        "timings_sec": {
            "parse_skymap": round(t_parse, 3),
            "stage1_spatial": round(t_spatial, 3),
            "stage2_distance": round(t_dist, 3),
            "feature_assembly": round(t_features, 3),
            "db_write": round(t_write, 3),
            "total": round(total_sec, 3),
        },
        "within_60s_sla": total_sec < 60.0,
    }


def main() -> None:
    conn = get_db_connection()
    if conn is None:
        raise RuntimeError("Could not connect to PostgreSQL.")
    try:
        results: List[Dict[str, Any]] = []
        for spec in DEFAULT_BENCHMARKS:
            if Path(spec["skymap_path"]).exists():
                results.append(profile_event(conn, spec, persist=True))
        out_path = Path("data/processed/phase2_crossmatch_benchmark.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(json.dumps(results, indent=2))
    finally:
        release_db_connection(conn)


if __name__ == "__main__":
    main()
