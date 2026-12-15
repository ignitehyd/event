import json
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from fastapi import HTTPException, status

from app.db import db
from app.utils.security import sha256_hex

_CATALOG_CACHE_TTL_SECONDS = 30.0
_CATALOG_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_CATALOG_CACHE_LOCK = threading.Lock()


def get_cached_event_catalog(slug: str, access_code: Optional[str]) -> Optional[Dict[str, Any]]:
    code = access_code.strip() if isinstance(access_code, str) else ""
    cache_key = (slug, code)
    now = time.monotonic()
    with _CATALOG_CACHE_LOCK:
        cached = _CATALOG_CACHE.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]
    return None


def set_cached_event_catalog(slug: str, access_code: Optional[str], catalog: Dict[str, Any]) -> None:
    code = access_code.strip() if isinstance(access_code, str) else ""
    cache_key = (slug, code)
    with _CATALOG_CACHE_LOCK:
        _CATALOG_CACHE[cache_key] = (time.monotonic() + _CATALOG_CACHE_TTL_SECONDS, catalog)


def invalidate_event_catalog_cache() -> None:
    with _CATALOG_CACHE_LOCK:
        _CATALOG_CACHE.clear()


DEFAULT_VENUE_CONTACT: Dict[str, str] = {
    "hosted_by": "IGNITE.HYD × EESAREKKADA",
    "contact_phone": "+91 63052 77053",
    "contact_email": "contact@ignitehyd.in",
    "schedule_label": "",
    "map_query": "",
    "latitude": "",
    "longitude": "",
    "google_maps_url": "",
}


def resolve_venue_contact(settings_by_key: Dict[str, Any], event_id: str) -> Dict[str, str]:
    merged = dict(DEFAULT_VENUE_CONTACT)
    for key in ("venue_contact", f"venue_contact:{event_id}"):
        raw = settings_by_key.get(key)
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                raw = None
        if isinstance(raw, dict):
            for field in DEFAULT_VENUE_CONTACT:
                if field in raw and raw[field] is not None:
                    merged[field] = str(raw[field])
    return merged


def get_system_setting(key: str, default: Dict[str, Any]) -> Dict[str, Any]:
    row = db.fetch_one("SELECT value FROM system_settings WHERE key = %s", (key,))
    if not row:
        return default
    val = row["value"]
    if isinstance(val, str):
        return json.loads(val)
    return val


def _within_window(starts_at: Optional[str], ends_at: Optional[str]) -> bool:
    now = datetime.now(timezone.utc)
    if starts_at:
        s = datetime.fromisoformat(str(starts_at).replace("Z", "+00:00"))
        if now < s:
            return False
    if ends_at:
        e = datetime.fromisoformat(str(ends_at).replace("Z", "+00:00"))
        if now > e:
            return False
    return True


def resolve_active_pricing_phase_from_rows(
    phases: list[Dict[str, Any]],
    global_eb: Dict[str, Any],
    access_code: Optional[str] = None,
    pending_counts_by_phase: Optional[Dict[str, int]] = None,
    requested_qty: int = 1,
) -> Dict[str, Any]:
    by_type = {p["phase_type"]: p for p in phases}

    eb = by_type.get("EARLY_BIRD")
    fixed = by_type.get("FIXED")

    if eb and bool(global_eb.get("enabled", True)) and bool(eb.get("is_enabled")):
        pending = (pending_counts_by_phase or {}).get(eb["id"], 0)
        quota_ok = eb["quota_limit"] is None or (int(eb["sold_count"]) + pending + max(0, requested_qty - 1)) < int(eb["quota_limit"])
        window_ok = _within_window(eb.get("starts_at"), eb.get("ends_at"))
        code_ok = True
        if eb.get("access_code_hash"):
            code_ok = bool(access_code and sha256_hex(access_code.strip()) == eb["access_code_hash"])
        if quota_ok and window_ok and code_ok:
            return eb

    if fixed and bool(fixed.get("is_enabled")):
        return fixed

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="No active pricing phase is currently available for this ticket tier.",
    )


def resolve_active_pricing_phase(tier_id: str, access_code: Optional[str] = None) -> Dict[str, Any]:
    """
    Determines whether EARLY_BIRD or FIXED pricing applies for a tier,
    respecting Super Admin's global Early Bird toggle, per-tier toggle,
    quota_limit, time window, and optional access_code.
    """
    global_eb = get_system_setting("early_bird_global", {"enabled": True, "require_access_code": False})
    phases = db.fetch_all("SELECT * FROM tier_pricing_phases WHERE tier_id = %s", (tier_id,))
    return resolve_active_pricing_phase_from_rows(phases, global_eb, access_code)


def calculate_convenience_fee(subtotal: float) -> float:
    cfg = get_system_setting("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5})
    if not cfg.get("enabled", False):
        return 0.0
    val = float(cfg.get("value", 0.0))
    if cfg.get("type") == "FLAT":
        return round(val, 2)
    return round(subtotal * (val / 100.0), 2)
