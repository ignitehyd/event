import csv
import io
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from app.config import settings
from app.db import db
from app.middleware.auth import require_event_assignment, require_roles
from app.schemas.admin import (
    AssignEventManagersRequest,
    AssignEventStaffRequest,
    ConvenienceFeeRequest,
    CreateEventRequest,
    CreateSettlementRequest,
    CreateStaffRequest,
    EarlyBirdGlobalRequest,
    EventSetupConfirmationRequest,
    UpdatePricingPhaseRequest,
    UpdateEventRequest,
    UpdateStaffRolesRequest,
    ReverseSettlementRequest,
    VenueContactUpdateRequest,
)
from app.services.admin_service import (
    assign_event_managers,
    assign_event_staff,
    attach_booking_tiers,
    create_event,
    create_settlement,
    create_staff_account,
    export_bookings_csv,
    export_food_checkins_csv,
    get_admin_bootstrap,
    get_admin_settings,
    get_finance_report,
    get_dashboard_metrics,
    list_attendee_report,
    list_event_staff_assignments,
    list_food_report,
    list_gate_report,
    list_settlements,
    resend_ticket_email,
    reverse_settlement,
    set_convenience_fee,
    set_early_bird_global,
    set_event_setup_confirmation,
    update_event,
    update_event_venue_contact,
    update_pricing_phase,
    update_staff_roles,
)
from app.services.payment_service import reconcile_reviewed_payment

router = APIRouter(prefix="/admin", tags=["Admin"])


def _assert_event_scope(staff: dict, event_id: Optional[str]) -> None:
    roles = set(staff.get("roles", []))
    if roles.intersection({"SUPER_ADMIN", "ADMIN"}):
        return
    if not event_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An assigned event_id is required for event managers.",
        )
    require_event_assignment(staff, event_id, "EVENT_MANAGER")


@router.get("/bootstrap")
def admin_bootstrap(
    event_id: Optional[str] = Query(default=None),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    return get_admin_bootstrap(staff, requested_event_id=event_id)


@router.get("/dashboard")
def dashboard(event_id: Optional[str] = Query(default=None), staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN"))):
    _assert_event_scope(staff, event_id)
    return get_dashboard_metrics(event_id=event_id)


@router.get("/events")
def list_admin_events(staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN"))):
    roles = set(staff.get("roles", []))
    if roles.intersection({"SUPER_ADMIN", "ADMIN"}):
        events = db.fetch_all("SELECT * FROM events ORDER BY start_time DESC")
    else:
        events = db.fetch_all(
            """
            SELECT DISTINCT e.*
            FROM events e
            WHERE EXISTS (
                SELECT 1 FROM event_staff_assignments a
                WHERE a.event_id = e.id AND a.user_id = %s AND a.role_name = 'EVENT_MANAGER'
            ) OR EXISTS (
                SELECT 1 FROM event_managers m WHERE m.event_id = e.id AND m.user_id = %s
            )
            ORDER BY e.start_time DESC
            """,
            (staff["id"], staff["id"]),
        )
    return {"events": events}


@router.post("/events", status_code=status.HTTP_201_CREATED)
def post_event(req: CreateEventRequest, staff: dict = Depends(require_roles("ADMIN"))):
    return create_event(req, actor_id=staff["id"])


@router.put("/events/{event_id}/setup-confirmation")
def put_event_setup(
    event_id: str,
    req: EventSetupConfirmationRequest,
    staff: dict = Depends(require_roles("SUPER_ADMIN")),
):
    return set_event_setup_confirmation(req, event_id=event_id, actor_id=staff["id"])


@router.get("/pricing")
def list_pricing(
    event_id: Optional[str] = Query(default=None),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    event_filter = "WHERE tc.event_id = %s" if event_id else ""
    rows = db.fetch_all(
        f"""
        SELECT tpp.*, tt.code AS tier_code, tt.name AS tier_name, tt.admits_count,
               tc.code AS category_code, tc.name AS category_name
        FROM tier_pricing_phases tpp
        JOIN ticket_tiers tt ON tt.id = tpp.tier_id
        JOIN ticket_categories tc ON tc.id = tt.category_id
        {event_filter}
        ORDER BY tc.display_order, tt.display_order, tpp.phase_type
        """,
        (event_id,) if event_id else (),
    )
    return {"pricing_phases": rows}


@router.patch("/pricing/{phase_id}")
def patch_pricing(phase_id: str, req: UpdatePricingPhaseRequest, staff: dict = Depends(require_roles("SUPER_ADMIN"))):
    return update_pricing_phase(phase_id, req, actor_id=staff["id"])


@router.get("/settings")
def read_admin_settings(staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN"))):
    return get_admin_settings()


@router.put("/settings/early-bird")
def put_early_bird_global(req: EarlyBirdGlobalRequest, staff: dict = Depends(require_roles("SUPER_ADMIN"))):
    return set_early_bird_global(req, actor_id=staff["id"])


@router.patch("/events/{event_id}")
def patch_event(
    event_id: str,
    req: UpdateEventRequest,
    staff: dict = Depends(require_roles("ADMIN")),
):
    return update_event(event_id, req, actor_id=staff["id"])


@router.put("/events/{event_id}/venue-contact")
def put_event_venue_contact(
    event_id: str,
    req: VenueContactUpdateRequest,
    staff: dict = Depends(require_roles("ADMIN")),
):
    return update_event_venue_contact(event_id, req, actor_id=staff["id"])


@router.put("/settings/convenience-fee")
def put_convenience_fee(req: ConvenienceFeeRequest, staff: dict = Depends(require_roles("SUPER_ADMIN"))):
    return set_convenience_fee(req, actor_id=staff["id"])


@router.get("/bookings")
def list_bookings(
    event_id: Optional[str] = Query(default=None),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    event_filter = "WHERE b.event_id = %s" if event_id else ""
    rows = db.fetch_all(
        f"""
        SELECT b.*, t.id AS ticket_id, t.ticket_code, t.admits_total, t.admits_used, t.food_claimed, t.status AS ticket_status
        FROM bookings b
        LEFT JOIN tickets t ON t.booking_id = b.id
        {event_filter}
        ORDER BY b.created_at DESC
        LIMIT 200
        """,
        (event_id,) if event_id else (),
    )
    for r in rows:
        r.pop("guest_token_hash", None)
        r.pop("email_guest_token_hash", None)
    attach_booking_tiers(rows)
    return {"bookings": rows}


@router.post("/bookings/{booking_id}/resend-ticket-email")
def resend_booking_ticket_email(
    booking_id: str,
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    booking = db.fetch_one("SELECT event_id FROM bookings WHERE id = %s", (booking_id,))
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")
    _assert_event_scope(staff, booking["event_id"])
    return resend_ticket_email(booking_id, actor_id=staff["id"], origin_url=settings.APP_URL)


@router.get("/payments/review")
def list_payment_reviews(
    event_id: str = Query(...),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    rows = db.fetch_all(
        """
        SELECT p.id AS payment_id, p.razorpay_order_id, p.razorpay_payment_id,
               p.amount, p.currency, p.status AS payment_status, p.updated_at,
               b.id AS booking_id, b.booking_ref, b.buyer_name, b.buyer_email,
               b.status AS booking_status, b.created_at, e.title AS event_title
        FROM payments p
        JOIN bookings b ON b.id = p.booking_id
        JOIN events e ON e.id = b.event_id
        WHERE p.status = 'PAID_REVIEW' AND b.event_id = %s
        ORDER BY p.updated_at DESC
        LIMIT 100
        """,
        (event_id,),
    )
    return {"payments": rows}


@router.post("/payments/{payment_id}/reconcile")
def reconcile_payment(
    payment_id: str,
    staff: dict = Depends(require_roles("ADMIN")),
):
    return reconcile_reviewed_payment(payment_id, actor_id=staff["id"], origin_url=settings.APP_URL)


@router.get("/reports/attendees")
def attendee_report(
    event_id: str = Query(...),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: Optional[str] = Query(default=None, max_length=120),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    return list_attendee_report(event_id, limit, offset, search)


@router.get("/reports/gate-entries")
def gate_entry_report(
    event_id: str = Query(...),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: Optional[str] = Query(default=None, max_length=120),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    return list_gate_report(event_id, limit, offset, search)


@router.get("/reports/food-claims")
def food_claim_report(
    event_id: str = Query(...),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: Optional[str] = Query(default=None, max_length=120),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    return list_food_report(event_id, limit, offset, search)


@router.get("/reports/finance")
def finance_report(
    event_id: str = Query(...),
    start_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="start_date must be on or before end_date.")
    return get_finance_report(event_id, start_date, end_date)


@router.get("/finance/settlements")
def get_settlements(
    event_id: str = Query(...),
    staff: dict = Depends(require_roles("ADMIN")),
):
    _assert_event_scope(staff, event_id)
    return list_settlements(event_id)


@router.post("/finance/events/{event_id}/settlements", status_code=status.HTTP_201_CREATED)
def post_settlement(
    event_id: str,
    req: CreateSettlementRequest,
    staff: dict = Depends(require_roles("ADMIN")),
):
    return create_settlement(event_id, req, actor_id=staff["id"])


@router.post("/finance/settlements/{settlement_id}/reverse")
def post_settlement_reversal(
    settlement_id: str,
    req: ReverseSettlementRequest,
    staff: dict = Depends(require_roles("ADMIN")),
):
    settlement = db.fetch_one("SELECT event_id FROM finance_settlements WHERE id = %s", (settlement_id,))
    if not settlement:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Settlement not found.")
    _assert_event_scope(staff, settlement["event_id"])
    return reverse_settlement(settlement_id, req, actor_id=staff["id"])


@router.get("/finance/settlements/{settlement_id}/receipt")
def settlement_receipt(
    settlement_id: str,
    staff: dict = Depends(require_roles("ADMIN")),
):
    settlement = db.fetch_one(
        """
        SELECT fs.*, e.title AS event_title, sp.full_name AS creator_name
        FROM finance_settlements fs
        JOIN events e ON e.id = fs.event_id
        LEFT JOIN staff_profiles sp ON sp.id = fs.created_by
        WHERE fs.id = %s
        """,
        (settlement_id,),
    )
    if not settlement:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Settlement not found.")
    _assert_event_scope(staff, settlement["event_id"])
    output = io.StringIO()
    writer = csv.writer(output)
    def safe(value):
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + value
        return value

    writer.writerow(["Settlement receipt"])
    writer.writerow(["Event", safe(settlement["event_title"])])
    writer.writerow(["Amount", settlement["amount"], settlement["currency"]])
    writer.writerow(["Settlement date", settlement["settlement_date"]])
    writer.writerow(["Reference", safe(settlement["reference"])])
    writer.writerow(["Notes", safe(settlement.get("notes") or "")])
    writer.writerow(["Recorded by", safe(settlement.get("creator_name") or "")])
    writer.writerow(["Recorded at", settlement["created_at"]])
    writer.writerow(["Status", "REVERSED" if settlement.get("reversed_at") else "RECORDED"])
    if settlement.get("reversed_at"):
        writer.writerow(["Reversed at", settlement["reversed_at"]])
        writer.writerow(["Reversal reason", safe(settlement.get("reversal_reason") or "")])
    filename = f"ignite-settlement-{settlement_id}.csv"
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/bookings/csv")
def bookings_csv(
    event_id: Optional[str] = Query(default=None),
    offline_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    booking_status: Optional[str] = Query(default=None),
    tier_filter: Optional[str] = Query(default=None),
    gate_status: Optional[Literal["ALL", "VALIDATED", "PENDING"]] = Query(default=None),
    food_status: Optional[Literal["ALL", "REDEEMED", "PENDING"]] = Query(default=None),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    csv_text = export_bookings_csv(
        event_id=event_id,
        offline_only=offline_only,
        search=search,
        booking_status=booking_status,
        tier_filter=tier_filter,
        gate_status=gate_status,
        food_status=food_status,
    )
    filename = "ignite-hyd-offline-cash.csv" if offline_only else "ignite-hyd-bookings.csv"
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/reports/food-checkins/csv")
def food_checkins_csv(
    event_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    booking_status: Optional[str] = Query(default=None),
    tier_filter: Optional[str] = Query(default=None),
    gate_status: Optional[Literal["ALL", "VALIDATED", "PENDING"]] = Query(default=None),
    food_status: Optional[Literal["ALL", "REDEEMED", "PENDING"]] = Query(default=None),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    return Response(
        content=export_food_checkins_csv(
            event_id=event_id,
            search=search,
            booking_status=booking_status,
            tier_filter=tier_filter,
            gate_status=gate_status,
            food_status=food_status,
        ),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=ignite-hyd-food-checkins.csv"},
    )


@router.get("/audit-logs")
def audit_logs(
    event_id: Optional[str] = Query(default=None),
    staff: dict = Depends(require_roles("EVENT_MANAGER", "ADMIN")),
):
    _assert_event_scope(staff, event_id)
    event_filter = ""
    params: tuple = ()
    if event_id:
        event_filter = """
            WHERE al.entity_id IN (SELECT CAST(id AS TEXT) FROM bookings WHERE event_id = %s)
               OR al.entity_id IN (
                   SELECT CAST(tpp.id AS TEXT) FROM tier_pricing_phases tpp
                   JOIN ticket_tiers tt ON tt.id = tpp.tier_id
                   JOIN ticket_categories tc ON tc.id = tt.category_id
                   WHERE tc.event_id = %s
               )
               OR al.entity_id IN (
                   SELECT CAST(p.id AS TEXT) FROM payments p
                   JOIN bookings b ON b.id = p.booking_id
                   WHERE b.event_id = %s
               )
               OR al.entity_id IN (
                   SELECT CAST(fs.id AS TEXT) FROM finance_settlements fs WHERE fs.event_id = %s
               )
               OR al.entity_id = %s
        """
        params = (event_id, event_id, event_id, event_id, event_id)
    rows = db.fetch_all(
        f"""
        SELECT al.id, al.action, al.entity_type, al.entity_id, al.metadata,
               al.ip_address, al.created_at, sp.full_name AS actor_name
        FROM audit_logs al
        LEFT JOIN staff_profiles sp ON sp.id = al.actor_id
        {event_filter}
        ORDER BY al.created_at DESC
        LIMIT 200
        """,
        params,
    )
    return {"audit_logs": rows}


@router.put("/events/{event_id}/managers")
def put_event_managers(
    event_id: str,
    req: AssignEventManagersRequest,
    staff: dict = Depends(require_roles("SUPER_ADMIN")),
):
    return assign_event_managers(event_id, req, actor_id=staff["id"])


@router.put("/events/{event_id}/staff")
def put_event_staff(
    event_id: str,
    req: AssignEventStaffRequest,
    staff: dict = Depends(require_roles("SUPER_ADMIN")),
):
    return assign_event_staff(event_id, req, actor_id=staff["id"])


@router.get("/events/{event_id}/staff")
def get_event_staff(
    event_id: str,
    staff: dict = Depends(require_roles("SUPER_ADMIN")),
):
    return list_event_staff_assignments(event_id)


@router.get("/staff")
def list_staff(staff: dict = Depends(require_roles("ADMIN"))):
    rows = db.fetch_all(
        """
        SELECT sp.id, sp.email, sp.full_name, sp.phone, sp.is_active, sp.created_at,
               r.name AS role_name
        FROM staff_profiles sp
        LEFT JOIN user_roles ur ON ur.user_id = sp.id
        LEFT JOIN roles r ON r.id = ur.role_id
        ORDER BY sp.created_at DESC
        """
    )
    by_id: dict[str, dict] = {}
    for row in rows:
        uid = row["id"]
        if uid not in by_id:
            by_id[uid] = {
                "id": uid,
                "email": row["email"],
                "full_name": row["full_name"],
                "phone": row["phone"],
                "is_active": row["is_active"],
                "created_at": row["created_at"],
                "roles": [],
            }
        if row.get("role_name") and row["role_name"] not in by_id[uid]["roles"]:
            by_id[uid]["roles"].append(row["role_name"])
    return {"staff": list(by_id.values())}


@router.post("/staff")
def create_staff(req: CreateStaffRequest, staff: dict = Depends(require_roles("SUPER_ADMIN"))):
    return create_staff_account(req)


@router.patch("/staff/{user_id}/roles")
def patch_staff_roles(user_id: str, req: UpdateStaffRolesRequest, staff: dict = Depends(require_roles("SUPER_ADMIN"))):
    return update_staff_roles(user_id, req, actor_id=staff["id"])
