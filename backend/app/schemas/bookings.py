from typing import List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class CartItemInput(BaseModel):
    tier_id: str
    quantity: int = Field(..., ge=1, le=20)


class CreateBookingRequest(BaseModel):
    event_id: str
    buyer_name: str = Field(..., min_length=2, max_length=120)
    buyer_email: EmailStr
    buyer_phone: str = Field(..., min_length=10, max_length=20)
    email_verification_token: str = Field(..., min_length=16)
    early_bird_access_code: Optional[str] = None
    items: List[CartItemInput] = Field(..., min_length=1, max_length=10)


class CreateOfflineBookingRequest(BaseModel):
    event_id: str
    buyer_name: str = Field(..., min_length=2, max_length=120)
    buyer_email: EmailStr
    buyer_phone: str = Field(..., min_length=10, max_length=20)
    payment_mode: Literal["CASH", "ONLINE"] = "CASH"
    early_bird_access_code: Optional[str] = None
    items: List[CartItemInput] = Field(..., min_length=1, max_length=10)
