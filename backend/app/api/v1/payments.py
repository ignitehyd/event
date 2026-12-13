from fastapi import APIRouter, Header, Request
from urllib.parse import urlsplit

from app.config import settings
from app.schemas.payments import CreateOrderRequest, RecoverTicketByEmailRequest, VerifyPaymentRequest
from app.services.payment_service import (
    create_razorpay_order,
    handle_razorpay_webhook,
    verify_payment_and_recover_tickets,
    verify_razorpay_payment,
)

router = APIRouter(tags=["Payments"])


def _origin_from_request(request: Request) -> str:
    candidate = request.headers.get("origin") or request.headers.get("referer")
    if candidate:
        try:
            parsed = urlsplit(candidate)
            origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
            if parsed.scheme in ("http", "https") and origin in settings.ALLOWED_ORIGINS:
                return origin
        except ValueError:
            pass
    return settings.APP_URL


@router.post("/payments/create-order")
def create_order(req: CreateOrderRequest):
    return create_razorpay_order(req.booking_id, req.guest_token)


@router.post("/payments/verify")
def verify_payment(req: VerifyPaymentRequest, request: Request):
    return verify_razorpay_payment(
        booking_id=req.booking_id,
        guest_token=req.guest_token,
        razorpay_order_id=req.razorpay_order_id,
        razorpay_payment_id=req.razorpay_payment_id,
        razorpay_signature=req.razorpay_signature,
        origin_url=_origin_from_request(request),
    )


@router.post("/payments/recover-by-email")
def recover_by_email(req: RecoverTicketByEmailRequest, request: Request):
    return verify_payment_and_recover_tickets(
        email=req.email,
        email_verification_token=req.email_verification_token,
        origin_url=_origin_from_request(request),
    )


@router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(default="")):
    raw_body = await request.body()
    return handle_razorpay_webhook(raw_body, x_razorpay_signature, settings.APP_URL)
