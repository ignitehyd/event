from fastapi import APIRouter, BackgroundTasks, Depends
from app.middleware.auth import require_event_assignment, require_roles
from app.schemas.validation import FoodValidateRequest, GateLookupRequest, GateValidateRequest
from app.services.ticket_service import (
    lookup_food_ticket,
    lookup_gate_ticket,
    validate_food_claim,
    validate_gate_entry,
)

router = APIRouter(prefix="/validation", tags=["Gate Validation"])


@router.post("/gate/lookup")
def gate_lookup(req: GateLookupRequest, staff: dict = Depends(require_roles("GATE_STAFF", "EVENT_MANAGER", "ADMIN"))):
    role = "GATE_STAFF" if "GATE_STAFF" in staff["roles"] else "EVENT_MANAGER"
    require_event_assignment(staff, req.event_id, role)
    return lookup_gate_ticket(req.event_id, qr_token=req.qr_token, ticket_code=req.ticket_code)


@router.post("/gate/validate")
def gate_validate(
    req: GateValidateRequest,
    background_tasks: BackgroundTasks,
    staff: dict = Depends(require_roles("GATE_STAFF", "EVENT_MANAGER", "ADMIN")),
):
    role = "GATE_STAFF" if "GATE_STAFF" in staff["roles"] else "EVENT_MANAGER"
    require_event_assignment(staff, req.event_id, role)
    return validate_gate_entry(
        event_id=req.event_id,
        ticket_id=req.ticket_id,
        headcount_entered=req.headcount_entered,
        staff_id=staff["id"],
        method=req.method,
        gate_location=req.gate_location or "Main Gate",
        notes=req.notes,
        background_tasks=background_tasks,
    )


@router.post("/food/lookup")
def food_lookup(req: GateLookupRequest, staff: dict = Depends(require_roles("FOOD_STAFF", "EVENT_MANAGER", "ADMIN"))):
    role = "FOOD_STAFF" if "FOOD_STAFF" in staff["roles"] else "EVENT_MANAGER"
    require_event_assignment(staff, req.event_id, role)
    return lookup_food_ticket(req.event_id, qr_token=req.qr_token, ticket_code=req.ticket_code)


@router.post("/food/validate")
def food_validate(
    req: FoodValidateRequest,
    background_tasks: BackgroundTasks,
    staff: dict = Depends(require_roles("FOOD_STAFF", "EVENT_MANAGER", "ADMIN")),
):
    role = "FOOD_STAFF" if "FOOD_STAFF" in staff["roles"] else "EVENT_MANAGER"
    require_event_assignment(staff, req.event_id, role)
    return validate_food_claim(
        event_id=req.event_id,
        ticket_id=req.ticket_id,
        quantity=req.quantity,
        staff_id=staff["id"],
        method=req.method,
        counter=req.counter or "Main Counter",
        notes=req.notes,
        background_tasks=background_tasks,
    )
