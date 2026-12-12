from fastapi import APIRouter
from app.schemas.bookings import CreateBookingRequest
from app.services.booking_service import create_guest_booking

router = APIRouter(prefix="/bookings", tags=["Bookings"])


@router.post("")
def create_booking(req: CreateBookingRequest):
    return create_guest_booking(req)
