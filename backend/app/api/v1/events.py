import json
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException, Query, status

from app.db import db
from app.services.pricing_service import (
    get_cached_event_catalog,
    resolve_active_pricing_phase_from_rows,
    resolve_venue_contact,
    set_cached_event_catalog,
)

router = APIRouter(prefix="/events", tags=["Events"])


def _build_event_catalog(event: dict, access_code: Optional[str] = None, conn: Any = None) -> dict:
    active_filter = 1 if db.use_sqlite else True
    venue_key = f"venue_contact:{event['id']}"
    if conn is not None:
        setting_rows = db.query_all(
            conn,
            "SELECT key, value FROM system_settings WHERE key IN (%s, %s, %s, %s)",
            ("early_bird_global", "convenience_fee", "venue_contact", venue_key),
        )
        catalog_rows = db.query_all(
            conn,
            """
            SELECT tc.id AS cat_id, tc.code AS cat_code, tc.name AS cat_name, tc.description AS cat_desc,
                   tc.perks AS cat_perks, tc.display_order AS cat_order,
                   tt.id AS tier_id, tt.code AS tier_code, tt.name AS tier_name, tt.description AS tier_desc,
                   tt.admits_count, tt.max_per_order, tt.display_order AS tier_order,
                   tpp.id AS phase_id, tpp.phase_type, tpp.price, tpp.is_enabled AS phase_enabled,
                   tpp.quota_limit, tpp.sold_count, tpp.starts_at, tpp.ends_at, tpp.access_code_hash
            FROM ticket_categories tc
            LEFT JOIN ticket_tiers tt ON tt.category_id = tc.id AND tt.is_active = %s
            LEFT JOIN tier_pricing_phases tpp ON tpp.tier_id = tt.id
            WHERE tc.event_id = %s AND tc.is_active = %s
            ORDER BY tc.display_order, tt.display_order
            """,
            (active_filter, event["id"], active_filter),
        )
    else:
        with db.read_connection() as read_conn:
            setting_rows = db.query_all(
                read_conn,
                "SELECT key, value FROM system_settings WHERE key IN (%s, %s, %s, %s)",
                ("early_bird_global", "convenience_fee", "venue_contact", venue_key),
            )
            catalog_rows = db.query_all(
                read_conn,
                """
                SELECT tc.id AS cat_id, tc.code AS cat_code, tc.name AS cat_name, tc.description AS cat_desc,
                       tc.perks AS cat_perks, tc.display_order AS cat_order,
                       tt.id AS tier_id, tt.code AS tier_code, tt.name AS tier_name, tt.description AS tier_desc,
                       tt.admits_count, tt.max_per_order, tt.display_order AS tier_order,
                       tpp.id AS phase_id, tpp.phase_type, tpp.price, tpp.is_enabled AS phase_enabled,
                       tpp.quota_limit, tpp.sold_count, tpp.starts_at, tpp.ends_at, tpp.access_code_hash
                FROM ticket_categories tc
                LEFT JOIN ticket_tiers tt ON tt.category_id = tc.id AND tt.is_active = %s
                LEFT JOIN tier_pricing_phases tpp ON tpp.tier_id = tt.id
                WHERE tc.event_id = %s AND tc.is_active = %s
                ORDER BY tc.display_order, tt.display_order
                """,
                (active_filter, event["id"], active_filter),
            )
    settings_by_key = {}
    for row in setting_rows:
        value = row["value"]
        settings_by_key[row["key"]] = json.loads(value) if isinstance(value, str) else value
    global_eb = settings_by_key.get("early_bird_global", {"enabled": True, "require_access_code": False})
    conv_fee = settings_by_key.get("convenience_fee", {"enabled": True, "type": "PERCENTAGE", "value": 2.5})
    venue_contact = resolve_venue_contact(settings_by_key, event["id"])

    categories_map: Dict[str, Dict[str, Any]] = {}
    tiers_map: Dict[str, Dict[str, Any]] = {}
    phases_by_tier: Dict[str, list] = {}

    for row in catalog_rows:
        cat_id = row["cat_id"]
        if cat_id not in categories_map:
            perks = row.get("cat_perks", "[]")
            if isinstance(perks, str):
                perks = json.loads(perks)
            categories_map[cat_id] = {
                "id": cat_id,
                "code": row["cat_code"],
                "name": row["cat_name"],
                "description": row["cat_desc"],
                "perks": perks,
                "tier_ids": [],
            }

        tier_id = row.get("tier_id")
        if tier_id and tier_id not in tiers_map:
            tiers_map[tier_id] = {
                "id": tier_id,
                "code": row["tier_code"],
                "name": row["tier_name"],
                "description": row["tier_desc"],
                "admits_count": int(row["admits_count"]),
                "max_per_order": int(row["max_per_order"]),
            }
            categories_map[cat_id]["tier_ids"].append(tier_id)

        phase_id = row.get("phase_id")
        if tier_id and phase_id:
            phases_by_tier.setdefault(tier_id, []).append(
                {
                    "id": phase_id,
                    "phase_type": row["phase_type"],
                    "price": row["price"],
                    "is_enabled": row["phase_enabled"],
                    "quota_limit": row["quota_limit"],
                    "sold_count": row["sold_count"],
                    "starts_at": row["starts_at"],
                    "ends_at": row["ends_at"],
                    "access_code_hash": row["access_code_hash"],
                }
            )

    result_cats = []
    for cat in categories_map.values():
        result_tiers = []
        for tier_id in cat["tier_ids"]:
            tier = tiers_map[tier_id]
            tier_phases = phases_by_tier.get(tier_id, [])
            try:
                active_phase = resolve_active_pricing_phase_from_rows(tier_phases, global_eb, access_code)
            except HTTPException:
                active_phase = None

            sanitized_phases = [
                {
                    "id": p["id"],
                    "phase_type": p["phase_type"],
                    "price": float(p["price"]),
                    "is_enabled": bool(p["is_enabled"]),
                    "quota_limit": p["quota_limit"],
                    "sold_count": int(p["sold_count"]),
                    "requires_access_code": bool(p.get("access_code_hash")),
                }
                for p in tier_phases
            ]

            result_tiers.append(
                {
                    **tier,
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
                "perks": cat["perks"],
                "tiers": result_tiers,
            }
        )

    return {
        **event,
        "event_setup_confirmed": bool(event.get("setup_confirmed", False)),
        "early_bird_global": global_eb,
        "convenience_fee": conv_fee,
        "venue_contact": venue_contact,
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
    cached = get_cached_event_catalog(slug, access_code)
    if cached is not None:
        return cached

    with db.read_connection() as conn:
        event = db.query_one(conn, "SELECT * FROM events WHERE slug = %s", (slug,))
        if not event or event["status"] not in ("PUBLISHED", "LIVE", "REGISTRATION_CLOSED"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
        catalog = _build_event_catalog(event, access_code=access_code, conn=conn)
    set_cached_event_catalog(slug, access_code, catalog)
    return catalog


def warmup_flagship_event() -> None:
    try:
        get_event_by_slug("ignite-hyd-nye", access_code=None)
    except Exception:
        pass
