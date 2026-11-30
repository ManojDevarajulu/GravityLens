"""Automated retraction handling for invalidated LVK GW alerts."""

from __future__ import annotations

from src.alert.voevent_parser import ParsedAlert
from src.database.event_store import update_event_status


def handle_retraction(conn, alert: ParsedAlert, delete_candidates: bool = False) -> bool:
    """
    Invalidate a retracted event in PostgreSQL.

    Per Data Dictionary conventions, retracted events retain `pipeline_status = 'retracted'`
    so they are excluded from downstream evaluation, with optional candidate cleanup.
    """
    if not alert.is_retraction:
        return False

    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM event WHERE event_id = %s;", (alert.event_id,))
        exists = cur.fetchone() is not None
        if exists:
            if delete_candidates:
                cur.execute("DELETE FROM candidate WHERE event_id = %s;", (alert.event_id,))
            update_event_status(conn, alert.event_id, "retracted")
            return True

        cur.execute(
            """
            INSERT INTO event (
                event_id, alert_received_utc, skymap_file_path, skymap_nside,
                distance_mode_mpc, distance_sigma_mpc, p_bns, p_nsbh, p_bbh,
                p_terrestrial, pipeline_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'retracted')
            ON CONFLICT (event_id) DO UPDATE SET pipeline_status = 'retracted';
            """,
            (
                alert.event_id,
                alert.alert_received_utc,
                "retracted://none",
                512,
                0.0,
                0.0,
                alert.p_bns,
                alert.p_nsbh,
                alert.p_bbh,
                alert.p_terrestrial,
            ),
        )
    conn.commit()
    return True
