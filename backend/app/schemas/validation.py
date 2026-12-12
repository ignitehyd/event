from typing import Optional
from pydantic import BaseModel, Field


class GateLookupRequest(BaseModel):
    event_id: str
    qr_token: Optional[str] = None
    ticket_code: Optional[str] = Field(default=None, min_length=6, max_length=6)


class GateValidateRequest(BaseModel):
    event_id: str
    ticket_id: str
    headcount_entered: int = Field(..., ge=1, le=100)
    method: str = Field(..., pattern="^(QR|MANUAL)$")
    gate_location: Optional[str] = "Main Gate"
    notes: Optional[str] = None


class FoodValidateRequest(BaseModel):
    event_id: str
    ticket_id: str
    quantity: int = Field(..., ge=1, le=100)
    method: str = Field(..., pattern="^(QR|MANUAL)$")
    counter: Optional[str] = "Main Counter"
    notes: Optional[str] = None
