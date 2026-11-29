"""Unified LVK alert parser supporting O4/IR1 IGWN Kafka JSON and O3 VOEvent XML."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Dict, Optional
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class ParsedAlert:
    """Normalized gravitational-wave alert metadata matching `event` schema."""

    event_id: str
    alert_type: str
    alert_received_utc: datetime
    p_bns: float
    p_nsbh: float
    p_bbh: float
    p_terrestrial: float
    skymap_bytes: Optional[bytes] = None
    skymap_url: Optional[str] = None
    source_format: str = "igwn_json"
    is_retraction: bool = False
    is_significant: bool = True

    def should_process(self, min_p_bns: float = 0.0, max_p_terrestrial: float = 0.5) -> bool:
        """Return True if alert is an actionable astrophysical event for candidate crossmatch."""
        if self.is_retraction or not self.is_significant:
            return False
        if self.p_terrestrial > max_p_terrestrial:
            return False
        if self.p_bns < min_p_bns and self.p_nsbh < min_p_bns:
            return False
        return True


def _parse_utc(timestamp_str: Optional[str]) -> datetime:
    if not timestamp_str:
        return datetime.now(timezone.utc)
    cleaned = timestamp_str.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_igwn_json_alert(payload: str | bytes | Dict[str, Any]) -> ParsedAlert:
    """Parse an O4/IR1 IGWN GCN Kafka JSON alert (`igwn.gwalert`)."""
    data = json.loads(payload) if isinstance(payload, (str, bytes)) else payload
    event_id = str(data.get("superevent_id") or data.get("graceid") or "").strip()
    if not event_id:
        raise ValueError("IGWN alert payload missing 'superevent_id'.")

    alert_type = str(data.get("alert_type", "INITIAL")).upper()
    is_retraction = alert_type == "RETRACTION"
    received_utc = _parse_utc(data.get("time_created"))

    event_obj = data.get("event") or {}
    classification = event_obj.get("classification") or {}
    significant_raw = event_obj.get("significant")
    is_significant = True if significant_raw is None else bool(significant_raw)
    if alert_type == "EARLYWARNING":
        is_significant = False

    skymap_b64 = event_obj.get("skymap")
    skymap_bytes = base64.b64decode(skymap_b64) if skymap_b64 else None
    urls = data.get("urls") or {}
    skymap_url = event_obj.get("skymap_url") or urls.get("skymap")

    return ParsedAlert(
        event_id=event_id,
        alert_type=alert_type,
        alert_received_utc=received_utc,
        p_bns=float(classification.get("BNS", 0.0)),
        p_nsbh=float(classification.get("NSBH", 0.0)),
        p_bbh=float(classification.get("BBH", 0.0)),
        p_terrestrial=float(classification.get("Terrestrial", 0.0)),
        skymap_bytes=skymap_bytes,
        skymap_url=skymap_url,
        source_format="igwn_json",
        is_retraction=is_retraction,
        is_significant=is_significant,
    )


def parse_voevent_xml(xml_payload: str | bytes) -> ParsedAlert:
    """Parse a legacy O3/GCN VOEvent XML notice."""
    root = ET.fromstring(xml_payload)
    params: Dict[str, str] = {}
    for elem in root.iter():
        if elem.tag.endswith("Param"):
            name = elem.attrib.get("name")
            value = elem.attrib.get("value")
            if name is not None and value is not None:
                params[name] = value

    event_id = params.get("GraceID", "").strip()
    if not event_id:
        ivorn = root.attrib.get("ivorn", "")
        event_id = ivorn.split("#")[-1].split("-")[0].strip()
    if not event_id:
        raise ValueError("VOEvent XML missing GraceID.")

    alert_type = params.get("AlertType", "Initial").upper()
    is_retraction = alert_type == "RETRACTION" or "retraction" in root.attrib.get("ivorn", "").lower()
    significant_val = params.get("Significant", "1")
    is_significant = str(significant_val).strip() not in {"0", "false", "False"}
    if alert_type == "EARLYWARNING":
        is_significant = False

    date_node = next((el for el in root.iter() if el.tag.endswith("Date")), None)
    received_utc = _parse_utc(date_node.text if date_node is not None else None)

    return ParsedAlert(
        event_id=event_id,
        alert_type=alert_type,
        alert_received_utc=received_utc,
        p_bns=float(params.get("BNS", 0.0)),
        p_nsbh=float(params.get("NSBH", 0.0)),
        p_bbh=float(params.get("BBH", 0.0)),
        p_terrestrial=float(params.get("Terrestrial", 0.0)),
        skymap_bytes=None,
        skymap_url=params.get("skymap_fits"),
        source_format="voevent_xml",
        is_retraction=is_retraction,
        is_significant=is_significant,
    )


def parse_alert(payload: str | bytes | Dict[str, Any]) -> ParsedAlert:
    """Auto-detect IGWN JSON vs VOEvent XML alert payloads."""
    if isinstance(payload, dict):
        return parse_igwn_json_alert(payload)
    text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
    stripped = text.lstrip()
    if stripped.startswith("{"):
        return parse_igwn_json_alert(stripped)
    if stripped.startswith("<"):
        return parse_voevent_xml(stripped)
    raise ValueError("Unsupported alert payload format (expected JSON or XML).")
