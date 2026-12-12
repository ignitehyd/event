import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from fastapi import HTTPException, status

from app.db import db
from app.utils.security import sha256_hex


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
) -> Dict[str, Any]:
    by_type = {p["phase_type"]: p for p in phases}

    eb = by_type.get("EARLY_BIRD")
    fixed = by_type.get("FIXED")

    if eb and bool(global_eb.get("enabled", True)) and bool(eb.get("is_enabled")):
        quota_ok = eb["quota_limit"] is None or int(eb["sold_count"]) < int(eb["quota_limit"])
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
