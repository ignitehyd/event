import secrets
from datetime import datetime, timedelta, timezone
import uuid
from typing import Optional
from fastapi import HTTPException, status

from app.db import db
from app.services.email_service import send_otp_email, send_recovery_otp_email
from app.utils.security import generate_otp_code, now_iso, sha256_hex

ALLOWED_OTP_PURPOSES = ("BOOKING_CHECKOUT", "PAYMENT_RECOVERY")


def _normalize_purpose(purpose: str) -> str:
    if purpose not in ALLOWED_OTP_PURPOSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported OTP verification purpose.")
    return purpose


def send_email_otp(email: str, purpose: str = "BOOKING_CHECKOUT") -> dict:
    purpose = _normalize_purpose(purpose)
    normalized_email = email.strip().lower()
    latest = db.fetch_one(
        """
        SELECT created_at FROM email_otp_verifications
        WHERE email = %s AND purpose = %s
        ORDER BY created_at DESC LIMIT 1
        """,
        (normalized_email, purpose),
    )
    if latest and latest.get("created_at"):
        created = datetime.fromisoformat(str(latest["created_at"]).replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - created).total_seconds() < 30:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Please wait 30 seconds before requesting another OTP.",
            )

    otp = generate_otp_code()
    otp_id = str(uuid.uuid4())
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()

    db.execute(
        """
        INSERT INTO email_otp_verifications (id, email, otp_hash, purpose, expires_at)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (otp_id, normalized_email, sha256_hex(f"{normalized_email}:{otp}"), purpose, expires_at),
    )
    if purpose == "PAYMENT_RECOVERY":
        send_recovery_otp_email(normalized_email, otp)
    else:
        send_otp_email(normalized_email, otp)
    return {
        "sent": True,
        "email": normalized_email,
        "purpose": purpose,
        "expires_in_seconds": 600,
    }


def verify_email_otp(email: str, otp: str, purpose: str = "BOOKING_CHECKOUT") -> dict:
    purpose = _normalize_purpose(purpose)
    normalized_email = email.strip().lower()
    records = db.fetch_all(
        """
        SELECT * FROM email_otp_verifications
        WHERE email = %s AND purpose = %s
        ORDER BY created_at DESC LIMIT 5
        """,
        (normalized_email, purpose),
    )
    if not records:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No OTP found for this email. Please request a new code.")

    latest = records[0]
    if latest["verified_at"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This OTP was already used. Request a new code if needed.")

    if int(latest["attempts"]) >= int(latest["max_attempts"]):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many failed attempts. Please request a new OTP.")

    now = datetime.now(timezone.utc)
    expected_hash = sha256_hex(f"{normalized_email}:{otp.strip()}")

    matched = None
    any_unexpired = False
    for rec in records:
        if rec["verified_at"] or int(rec["attempts"]) >= int(rec["max_attempts"]):
            continue
        exp = datetime.fromisoformat(str(rec["expires_at"]).replace("Z", "+00:00"))
        if now <= exp:
            any_unexpired = True
            if rec["otp_hash"] == expected_hash:
                matched = rec
                break

    if not any_unexpired:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired. Please request a new code.")

    if not matched:
        db.execute("UPDATE email_otp_verifications SET attempts = attempts + 1 WHERE id = %s", (latest["id"],))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code.")

    raw_token = f"{normalized_email}:{secrets.token_urlsafe(24)}"
    token_hash = sha256_hex(raw_token)
    db.execute(
        """
        UPDATE email_otp_verifications
        SET verified_at = %s, verification_token_hash = %s
        WHERE id = %s
        """,
        (now_iso(), token_hash, matched["id"]),
    )
    return {
        "verified": True,
        "email": normalized_email,
        "purpose": purpose,
        "email_verification_token": raw_token,
    }


def send_checkout_otp(email: str) -> dict:
    return send_email_otp(email, purpose="BOOKING_CHECKOUT")


def verify_checkout_otp(email: str, otp: str) -> dict:
    return verify_email_otp(email, otp, purpose="BOOKING_CHECKOUT")


def assert_email_verified_token(
    email: str,
    raw_token: str,
    purpose: str = "BOOKING_CHECKOUT",
    max_age_minutes: Optional[int] = None,
) -> None:
    purpose = _normalize_purpose(purpose)
    normalized_email = email.strip().lower()
    token_hash = sha256_hex(raw_token.strip())
    record = db.fetch_one(
        """
        SELECT id, email, verified_at FROM email_otp_verifications
        WHERE email = %s AND purpose = %s AND verification_token_hash = %s AND verified_at IS NOT NULL
        """,
        (normalized_email, purpose, token_hash),
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is not verified or was changed. Please verify your email with OTP before continuing.",
        )
    if max_age_minutes is not None:
        verified_at = datetime.fromisoformat(str(record["verified_at"]).replace("Z", "+00:00"))
        if verified_at.tzinfo is None:
            verified_at = verified_at.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - verified_at).total_seconds() > max_age_minutes * 60:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP verification expired. Please verify your email with a fresh OTP.",
            )
