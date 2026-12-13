from pydantic import BaseModel, EmailStr, Field


class CreateOrderRequest(BaseModel):
    booking_id: str
    guest_token: str


class VerifyPaymentRequest(BaseModel):
    booking_id: str
    guest_token: str
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class RecoverTicketByEmailRequest(BaseModel):
    email: EmailStr
    email_verification_token: str = Field(..., min_length=10)
