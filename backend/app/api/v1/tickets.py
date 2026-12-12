from typing import Optional
from fastapi import APIRouter, Query
from app.services.ticket_service import get_ticket_for_guest

router = APIRouter(prefix="/tickets", tags=["Tickets"])


@router.get("/{ticket_id}")
def get_ticket(ticket_id: str, token: Optional[str] = Query(default=None)):
    return get_ticket_for_guest(ticket_id, token)
