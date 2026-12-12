from fastapi import APIRouter
from app.schemas.otp import SendOtpRequest, VerifyOtpRequest
from app.services.otp_service import send_checkout_otp, verify_checkout_otp

router = APIRouter(prefix="/otp", tags=["Email OTP"])


@router.post("/send")
def send_otp(req: SendOtpRequest):
    return send_checkout_otp(req.email)


@router.post("/verify")
def verify_otp(req: VerifyOtpRequest):
    return verify_checkout_otp(req.email, req.otp)
