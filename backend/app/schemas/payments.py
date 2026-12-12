from typing import Optional
from pydantic import BaseModel, Field


class CreateOrderRequest(BaseModel):
    booking_id: str
    guest_token: str


class VerifyPaymentRequest(BaseModel):
    booking_id: str
    guest_token: str
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
