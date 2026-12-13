from typing import Literal
from pydantic import BaseModel, EmailStr, Field

OtpPurpose = Literal["BOOKING_CHECKOUT", "PAYMENT_RECOVERY"]


class SendOtpRequest(BaseModel):
    email: EmailStr
    purpose: OtpPurpose = "BOOKING_CHECKOUT"


class VerifyOtpRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: OtpPurpose = "BOOKING_CHECKOUT"
