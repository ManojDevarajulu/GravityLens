"""Thin IGWN / GCN alert consumer wrapping deterministic Phase 2 crossmatching."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from src.alert.retraction_handler import handle_retraction
from src.alert.skymap_parser import load_skymap
from src.alert.voevent_parser import ParsedAlert, parse_alert
from src.crossmatch.candidate_writer import write_candidates
from src.crossmatch.distance_filter import apply_distance_filter
from src.crossmatch.feature_assembler import assemble_candidate_features
from src.crossmatch.spatial_filter import query_spatial_candidates
from src.database.event_store import update_event_status, upsert_event


def process_alert_payload(
    conn,
    payload: str | bytes | Dict[str, Any],
    skymap_file_path: Optional[Path | str] = None,
    cache_dir: Path = Path("data/raw/skymaps/cache"),
    persist_candidates: bool = True,
) -> Dict[str, Any]:
    """
    Process a single IGWN JSON or VOEvent XML alert end-to-end:
    parse -> handle retraction or load skymap -> 2-stage crossmatch -> feature assembly -> DB persist.
    """
    alert: ParsedAlert = parse_alert(payload)
    if alert.is_retraction:
        retracted = handle_retraction(conn, alert)
        return {"event_id": alert.event_id, "status": "retracted", "retracted": retracted, "candidate_count": 0}

    if not alert.should_process():
        return {"event_id": alert.event_id, "status": "ignored", "candidate_count": 0}

    skymap, resolved_path = load_skymap(
        skymap_bytes=alert.skymap_bytes,
        file_path=skymap_file_path,
        url=alert.skymap_url,
        cache_dir=cache_dir,
    )

    if persist_candidates:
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

    spatial_df, level_used = query_spatial_candidates(conn, skymap.pixels_df)
    dist_df = apply_distance_filter(spatial_df)
    candidates_df = assemble_candidate_features(
        dist_df,
        distance_mode_mpc=skymap.distance_mode_mpc,
    )

    if persist_candidates:
        write_candidates(conn, alert.event_id, candidates_df)
        update_event_status(conn, alert.event_id, "complete")

    return {
        "event_id": alert.event_id,
        "status": "complete",
        "credible_level_used": level_used,
        "spatial_candidates": len(spatial_df),
        "candidate_count": len(candidates_df),
        "a90_deg2": skymap.localization_area_a90_deg2,
        "a95_deg2": skymap.localization_area_a95_deg2,
        "distance_mode_mpc": skymap.distance_mode_mpc,
        "candidates_df": candidates_df,
    }


def run_kafka_loop(
    bootstrap_servers: str,
    topic: str = "igwn.gwalert",
    group_id: str = "gravlens-mma-consumer",
    max_messages: Optional[int] = None,
) -> None:
    """Optional live Kafka consumer entrypoint using confluent_kafka."""
    from confluent_kafka import Consumer

    from src.database.connection import get_db_connection, release_db_connection

    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "auto.offset.reset": "latest",
        }
    )
    consumer.subscribe([topic])
    processed = 0

    try:
        while max_messages is None or processed < max_messages:
            msg = consumer.poll(timeout=1.0)
            if msg is None or msg.error():
                continue
            conn = get_db_connection()
            if conn is None:
                raise RuntimeError("Could not acquire database connection.")
            try:
                process_alert_payload(conn, msg.value())
                processed += 1
            finally:
                release_db_connection(conn)
    finally:
        consumer.close()
