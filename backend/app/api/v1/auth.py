from fastapi import APIRouter, Depends
from app.db import db
from app.middleware.auth import get_current_staff, require_roles

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get("/me")
def get_me(staff: dict = Depends(get_current_staff)):
    return staff


@router.get("/events")
def get_staff_events(
    staff: dict = Depends(
        require_roles("ADMIN", "EVENT_MANAGER", "OFFLINE_COLLECTOR", "GATE_STAFF", "FOOD_STAFF")
    ),
):
    roles = set(staff.get("roles", []))
    if roles.intersection({"SUPER_ADMIN", "ADMIN"}):
        events = db.fetch_all(
            "SELECT id, title, slug, status, setup_confirmed, start_time FROM events ORDER BY start_time DESC"
        )
        return {"events": events}

    clauses = []
    params = []
    assignment_roles = sorted(
        roles.intersection({"EVENT_MANAGER", "OFFLINE_COLLECTOR", "GATE_STAFF", "FOOD_STAFF"})
    )
    if assignment_roles:
        placeholders = ", ".join("%s" for _ in assignment_roles)
        clauses.append(
            f"""
            EXISTS (
                SELECT 1 FROM event_staff_assignments a
                WHERE a.event_id = e.id AND a.user_id = %s AND a.role_name IN ({placeholders})
            )
            """
        )
        params.extend([staff["id"], *assignment_roles])
    if "EVENT_MANAGER" in roles:
        clauses.append(
            "EXISTS (SELECT 1 FROM event_managers m WHERE m.event_id = e.id AND m.user_id = %s)"
        )
        params.append(staff["id"])
    if not clauses:
        return {"events": []}

    events = db.fetch_all(
        f"""
        SELECT e.id, e.title, e.slug, e.status, e.setup_confirmed, e.start_time
        FROM events e
        WHERE {" OR ".join(clauses)}
        ORDER BY e.start_time DESC
        """,
        tuple(params),
    )
    return {"events": events}
