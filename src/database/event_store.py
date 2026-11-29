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
) -> None:
    """Insert or update a GW event record in the `event` table."""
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
                pipeline_status = EXCLUDED.pipeline_status;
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
    conn.commit()


def update_event_status(conn, event_id: str, status: str) -> None:
    """Update `pipeline_status` for an existing event."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE event SET pipeline_status = %s WHERE event_id = %s;",
            (status, event_id),
        )
    conn.commit()
