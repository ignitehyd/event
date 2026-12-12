from fastapi import APIRouter, Depends

from app.middleware.auth import require_event_assignment, require_roles
from app.schemas.bookings import CreateOfflineBookingRequest
from app.services.booking_service import create_offline_booking

router = APIRouter(prefix="/offline", tags=["Offline Sales"])


@router.post("/registrations")
def create_registration(
    req: CreateOfflineBookingRequest,
    staff: dict = Depends(require_roles("OFFLINE_COLLECTOR", "ADMIN")),
):
    require_event_assignment(staff, req.event_id, "OFFLINE_COLLECTOR")
    return create_offline_booking(req, staff_id=staff["id"])
