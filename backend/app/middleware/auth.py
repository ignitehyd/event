from functools import lru_cache
from typing import Any, Dict, List, Optional
import jwt
from fastapi import Depends, Header, HTTPException, Request, status

from app.config import settings
from app.db import db


@lru_cache(maxsize=8)
def _get_jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, timeout=10)


def _decode_supabase_jwt(token: str) -> Dict[str, Any]:
    header = jwt.get_unverified_header(token)
    alg = header.get("alg", "HS256")

    if alg in ("RS256", "ES256") or (not settings.SUPABASE_JWT_SECRET and (settings.SUPABASE_JWKS_URL or settings.SUPABASE_URL)):
        jwks_url = settings.SUPABASE_JWKS_URL or f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json"
        kid = header.get("kid")
        if jwks_url and kid:
            signing_key = _get_jwks_client(jwks_url).get_signing_key(kid).key
            issuer = f"{settings.SUPABASE_URL}/auth/v1" if settings.SUPABASE_URL else None
            options = {"require": ["exp", "iat", "sub", "aud"]}
            if issuer:
                options["require"].append("iss")
            return jwt.decode(
                token,
                signing_key,
                algorithms=["RS256", "ES256", "HS256"],
                audience="authenticated",
                issuer=issuer,
                options=options,
            )

    if settings.SUPABASE_JWT_SECRET:
        issuer = ["supabase", f"{settings.SUPABASE_URL}/auth/v1"] if settings.SUPABASE_URL else "supabase"
        return jwt.decode(
            token,
            settings.SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Supabase JWT verification is not configured.",
    )


def get_current_staff(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_test_user_roles: Optional[str] = Header(default=None),
    x_test_user_id: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    # Test mode bypass only when app.state.testing is explicitly enabled in pytest
    if getattr(request.app.state, "testing", False) and x_test_user_roles:
        roles = [r.strip().upper() for r in x_test_user_roles.split(",") if r.strip()]
        return {
            "id": x_test_user_id or "00000000-0000-0000-0000-000000000001",
            "email": "test-staff@ignitehyd.in",
            "full_name": "Test Staff",
            "roles": roles,
        }

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")

    token = authorization.split(" ", 1)[1].strip()
    try:
        claims = _decode_supabase_jwt(token)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token.")

    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject.")

    rows = db.fetch_all(
        """
        SELECT sp.id, sp.email, sp.full_name, sp.is_active, r.name AS role_name
        FROM staff_profiles sp
        LEFT JOIN user_roles ur ON ur.user_id = sp.id
        LEFT JOIN roles r ON r.id = ur.role_id
        WHERE sp.id = %s
        """,
        (user_id,),
    )
    if not rows or not rows[0].get("is_active"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff account is inactive or not found.")

    profile = rows[0]
    roles = list(dict.fromkeys(r["role_name"] for r in rows if r.get("role_name")))
    return {
        "id": profile["id"],
        "email": profile["email"],
        "full_name": profile["full_name"],
        "roles": roles,
    }


def require_roles(*allowed_roles: str):
    def _checker(staff: Dict[str, Any] = Depends(get_current_staff)) -> Dict[str, Any]:
        staff_roles = set(staff.get("roles", []))
        if "SUPER_ADMIN" in staff_roles or staff_roles.intersection(set(allowed_roles)):
            return staff
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions.")
    return _checker


def require_event_assignment(staff: Dict[str, Any], event_id: str, role_name: str) -> None:
    roles = set(staff.get("roles", []))
    if roles.intersection({"SUPER_ADMIN", "ADMIN"}):
        return

    assigned = db.fetch_one(
        """
        SELECT id FROM event_staff_assignments
        WHERE event_id = %s AND user_id = %s AND role_name = %s
        """,
        (event_id, staff["id"], role_name),
    )
    if not assigned and role_name == "EVENT_MANAGER":
        assigned = db.fetch_one(
            "SELECT id FROM event_managers WHERE event_id = %s AND user_id = %s",
            (event_id, staff["id"]),
        )
    if not assigned:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not assigned to this event.")
