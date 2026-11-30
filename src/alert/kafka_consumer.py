"""Thin IGWN / GCN alert consumer wrapping deterministic Phase 2 crossmatching."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from src.alert.retraction_handler import handle_retraction
from src.alert.skymap_parser import load_skymap
from src.alert.voevent_parser import ParsedAlert, parse_alert
from src.crossmatch.candidate_writer import write_candidates
from src.crossmatch.distance_filter import apply_distance_filter
from src.crossmatch.feature_assembler import assemble_candidate_features
from src.crossmatch.spatial_filter import query_spatial_candidates
from src.database.connection import get_db_connection, release_db_connection
from src.database.event_store import record_crossmatch, update_event_status, upsert_event

logger = logging.getLogger(__name__)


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
        status = upsert_event(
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
        if status == "retracted":
            return {"event_id": alert.event_id, "status": "retracted", "candidate_count": 0}

    try:
        spatial = query_spatial_candidates(conn, skymap.pixels_df)
        dist_df = apply_distance_filter(spatial.candidates)
        candidates_df = assemble_candidate_features(
            dist_df,
            distance_mode_mpc=skymap.distance_mode_mpc,
        )
        if persist_candidates:
            write_candidates(conn, alert.event_id, candidates_df)
            record_crossmatch(conn, alert.event_id, spatial.credible_level_used, spatial.matched_count)
            update_event_status(conn, alert.event_id, "complete")
    except Exception:
        conn.rollback()
        if persist_candidates:
            update_event_status(conn, alert.event_id, "failed")
        raise

    if spatial.truncated:
        logger.warning(
            "%s: kept %d of %d matched galaxies", alert.event_id, len(candidates_df), spatial.matched_count
        )

    return {
        "event_id": alert.event_id,
        "status": "complete",
        "credible_level_used": spatial.credible_level_used,
        "matched_candidates": spatial.matched_count,
        "truncated": spatial.truncated,
        "candidate_count": len(candidates_df),
        "a90_deg2": skymap.localization_area_a90_deg2,
        "a95_deg2": skymap.localization_area_a95_deg2,
        "distance_mode_mpc": skymap.distance_mode_mpc,
        "candidates_df": candidates_df,
    }


def build_gcn_consumer(group_id: str = "gravlens-mma-consumer"):
    """Create an authenticated GCN Kafka consumer from GCN_CLIENT_ID / GCN_CLIENT_SECRET."""
    client_id = os.getenv("GCN_CLIENT_ID")
    client_secret = os.getenv("GCN_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise RuntimeError("Set GCN_CLIENT_ID and GCN_CLIENT_SECRET (create them at https://gcn.nasa.gov).")

    from gcn_kafka import Consumer

    return Consumer(
        config={"group.id": group_id, "auto.offset.reset": "latest"},
        client_id=client_id,
        client_secret=client_secret,
    )


def run_kafka_loop(
    topic: str = "igwn.gwalert",
    group_id: str = "gravlens-mma-consumer",
    max_messages: Optional[int] = None,
    consumer=None,
    acquire: Callable = get_db_connection,
    release: Callable = release_db_connection,
) -> None:
    """Consume alerts until stopped. A failing alert is logged and the loop carries on."""
    if consumer is None:
        consumer = build_gcn_consumer(group_id)
    consumer.subscribe([topic])
    processed = 0

    try:
        while max_messages is None or processed < max_messages:
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                logger.warning("Kafka error: %s", msg.error())
                continue
            conn = acquire()
            if conn is None:
                raise RuntimeError("Could not acquire database connection.")
            try:
                process_alert_payload(conn, msg.value())
            except Exception:
                logger.exception("Alert processing failed")
            finally:
                release(conn)
            processed += 1
    finally:
        consumer.close()
