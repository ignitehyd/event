from fastapi import APIRouter
from app.schemas.otp import SendOtpRequest, VerifyOtpRequest
from app.services.otp_service import send_email_otp, verify_email_otp

router = APIRouter(prefix="/otp", tags=["Email OTP"])


@router.post("/send")
def send_otp(req: SendOtpRequest):
    return send_email_otp(req.email, purpose=req.purpose)


@router.post("/verify")
def verify_otp(req: VerifyOtpRequest):
    return verify_email_otp(req.email, req.otp, purpose=req.purpose)
