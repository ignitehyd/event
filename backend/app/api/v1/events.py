import json
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status

from app.db import db
from app.services.pricing_service import resolve_active_pricing_phase_from_rows

router = APIRouter(prefix="/events", tags=["Events"])


def _build_event_catalog(event: dict, access_code: Optional[str] = None) -> dict:
    active_filter = 1 if db.use_sqlite else True
    categories = db.fetch_all(
        "SELECT * FROM ticket_categories WHERE event_id = %s AND is_active = %s ORDER BY display_order",
        (event["id"], active_filter),
    )
    setting_rows = db.fetch_all(
        "SELECT key, value FROM system_settings WHERE key IN (%s, %s)",
        ("early_bird_global", "convenience_fee"),
    )
    settings_by_key = {}
    for row in setting_rows:
        value = row["value"]
        settings_by_key[row["key"]] = json.loads(value) if isinstance(value, str) else value
    global_eb = settings_by_key.get("early_bird_global", {"enabled": True, "require_access_code": False})
    conv_fee = settings_by_key.get("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5})
    tiers = db.fetch_all(
        """
        SELECT tt.* FROM ticket_tiers tt
        JOIN ticket_categories tc ON tc.id = tt.category_id
        WHERE tc.event_id = %s AND tc.is_active = %s AND tt.is_active = %s
        ORDER BY tc.display_order, tt.display_order
        """,
        (event["id"], active_filter, active_filter),
    )
    tiers_by_category = {}
    for tier in tiers:
        tiers_by_category.setdefault(tier["category_id"], []).append(tier)

    phases = db.fetch_all(
        """
        SELECT tpp.* FROM tier_pricing_phases tpp
        JOIN ticket_tiers tt ON tt.id = tpp.tier_id
        JOIN ticket_categories tc ON tc.id = tt.category_id
        WHERE tc.event_id = %s AND tc.is_active = %s AND tt.is_active = %s
        """,
        (event["id"], active_filter, active_filter),
    )
    phases_by_tier = {}
    for phase in phases:
        phases_by_tier.setdefault(phase["tier_id"], []).append(phase)

    result_cats = []
    for cat in categories:
        perks = cat.get("perks", "[]")
        if isinstance(perks, str):
            perks = json.loads(perks)

        result_tiers = []
        for tier in tiers_by_category.get(cat["id"], []):
            tier_phases = phases_by_tier.get(tier["id"], [])
            try:
                active_phase = resolve_active_pricing_phase_from_rows(tier_phases, global_eb, access_code)
            except HTTPException:
                active_phase = None

            sanitized_phases = []
            for p in tier_phases:
                sanitized_phases.append(
                    {
                        "id": p["id"],
                        "phase_type": p["phase_type"],
                        "price": float(p["price"]),
                        "is_enabled": bool(p["is_enabled"]),
                        "quota_limit": p["quota_limit"],
                        "sold_count": int(p["sold_count"]),
                        "requires_access_code": bool(p.get("access_code_hash")),
                    }
                )

            result_tiers.append(
                {
                    "id": tier["id"],
                    "code": tier["code"],
                    "name": tier["name"],
                    "description": tier["description"],
                    "admits_count": int(tier["admits_count"]),
                    "max_per_order": int(tier["max_per_order"]),
                    "active_phase": {
                        "id": active_phase["id"],
                        "phase_type": active_phase["phase_type"],
                        "price": float(active_phase["price"]),
                        "quota_limit": active_phase["quota_limit"],
                        "sold_count": int(active_phase["sold_count"]),
                    } if active_phase else None,
                    "phases": sanitized_phases,
                }
            )

        result_cats.append(
            {
                "id": cat["id"],
                "code": cat["code"],
                "name": cat["name"],
                "description": cat["description"],
                "perks": perks,
                "tiers": result_tiers,
            }
        )

    return {
        **event,
        "event_setup_confirmed": bool(event.get("setup_confirmed", False)),
        "early_bird_global": global_eb,
        "convenience_fee": conv_fee,
        "categories": result_cats,
    }


@router.get("")
def list_events():
    events = db.fetch_all(
        "SELECT * FROM events WHERE status IN ('PUBLISHED', 'LIVE', 'REGISTRATION_CLOSED') ORDER BY start_time ASC"
    )
    return {"events": events}


@router.get("/{slug}")
def get_event_by_slug(slug: str, access_code: Optional[str] = Query(default=None)):
    event = db.fetch_one("SELECT * FROM events WHERE slug = %s", (slug,))
    if not event or event["status"] not in ("PUBLISHED", "LIVE", "REGISTRATION_CLOSED"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    return _build_event_catalog(event, access_code=access_code)
