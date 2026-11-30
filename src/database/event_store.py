"""PostgreSQL persistence helpers for GW events and retraction state."""

from __future__ import annotations

from typing import Optional

from src.alert.voevent_parser import ParsedAlert


def upsert_event(
    conn,
    alert: ParsedAlert,
    skymap_file_path: str,
    skymap_nside: int,
    distance_mode_mpc: float,
    distance_sigma_mpc: float,
    localization_area_a90_deg2: Optional[float],
    localization_area_a95_deg2: Optional[float],
    pipeline_status: str = "processing",
) -> str:
    """
    Insert or update a GW event record and return its stored status.
    A retracted event stays retracted, even if an older alert is replayed.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO event (
                event_id,
                alert_received_utc,
                skymap_file_path,
                skymap_nside,
                distance_mode_mpc,
                distance_sigma_mpc,
                localization_area_a90_deg2,
                localization_area_a95_deg2,
                p_bns,
                p_nsbh,
                p_bbh,
                p_terrestrial,
                pipeline_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO UPDATE SET
                alert_received_utc = EXCLUDED.alert_received_utc,
                skymap_file_path = EXCLUDED.skymap_file_path,
                skymap_nside = EXCLUDED.skymap_nside,
                distance_mode_mpc = EXCLUDED.distance_mode_mpc,
                distance_sigma_mpc = EXCLUDED.distance_sigma_mpc,
                localization_area_a90_deg2 = EXCLUDED.localization_area_a90_deg2,
                localization_area_a95_deg2 = EXCLUDED.localization_area_a95_deg2,
                p_bns = EXCLUDED.p_bns,
                p_nsbh = EXCLUDED.p_nsbh,
                p_bbh = EXCLUDED.p_bbh,
                p_terrestrial = EXCLUDED.p_terrestrial,
                pipeline_status = CASE WHEN event.pipeline_status = 'retracted'
                                       THEN event.pipeline_status
                                       ELSE EXCLUDED.pipeline_status END
            RETURNING pipeline_status;
            """,
            (
                alert.event_id,
                alert.alert_received_utc,
                skymap_file_path,
                int(skymap_nside),
                float(distance_mode_mpc),
                float(distance_sigma_mpc),
                float(localization_area_a90_deg2) if localization_area_a90_deg2 is not None else None,
                float(localization_area_a95_deg2) if localization_area_a95_deg2 is not None else None,
                float(alert.p_bns),
                float(alert.p_nsbh),
                float(alert.p_bbh),
                float(alert.p_terrestrial),
                pipeline_status,
            ),
        )
        stored_status = cur.fetchone()[0]
    conn.commit()
    return stored_status


def record_crossmatch(conn, event_id: str, credible_level_used: float, candidates_matched: int) -> None:
    """Record the credible level used and how many galaxies matched before any cap."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE event SET credible_level_used = %s, candidates_matched = %s WHERE event_id = %s;",
            (float(credible_level_used), int(candidates_matched), event_id),
        )
    conn.commit()


def update_event_status(conn, event_id: str, status: str) -> None:
    """Update `pipeline_status` for an existing event. Retraction is final."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE event SET pipeline_status = %s WHERE event_id = %s AND pipeline_status <> 'retracted';",
            (status, event_id),
        )
    conn.commit()
