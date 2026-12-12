import hashlib
import hmac
import json
import secrets
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.config import settings


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_otp_code() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


def generate_ticket_code() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


def generate_booking_ref() -> str:
    suffix = secrets.token_hex(3).upper()
    return f"IGN-{suffix}"


def _secret_bytes(primary: str, fallback: str = "dev-fallback-secret") -> bytes:
    val = primary or settings.SECRET_KEY or fallback
    return val.encode("utf-8")


def sign_qr_token(payload: Dict[str, Any]) -> str:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = urlsafe_b64encode(body).decode("ascii").rstrip("=")
    sig = hmac.new(_secret_bytes(settings.TICKET_SECRET_KEY), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_qr_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        b64, sig = token.strip().split(".", 1)
        expected = hmac.new(_secret_bytes(settings.TICKET_SECRET_KEY), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        return json.loads(urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None


def sign_guest_token(booking_id: str, email: str) -> str:
    raw = f"{booking_id}:{email.lower()}:{secrets.token_urlsafe(16)}"
    sig = hmac.new(_secret_bytes(settings.SECRET_KEY), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
