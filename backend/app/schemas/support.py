from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class CreateSupportRequest(BaseModel):
    requester_name: str = Field(..., min_length=2, max_length=120)
    requester_email: EmailStr
    requester_phone: Optional[str] = Field(default=None, max_length=20)
    booking_ref: Optional[str] = Field(default=None, max_length=32)
    category: str = Field(default="OTHER", pattern="^(PAYMENT|TICKET_PASS|OTP_EMAIL|GATE_ENTRY|OTHER)$")
    subject: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10, max_length=3000)


class UpdateSupportStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(OPEN|UNDER_PROCESS|RESOLVED)$")
    admin_response: Optional[str] = Field(default=None, max_length=3000)
    send_email: bool = True
