import json
import secrets
import uuid
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status

from app.db import db
from app.schemas.support import CreateSupportRequest, UpdateSupportStatusRequest
from app.services.email_service import send_support_status_email
from app.utils.security import now_iso


def _generate_support_number() -> str:
    return f"SUP-{secrets.token_hex(3).upper()}"


def create_support_request(req: CreateSupportRequest) -> Dict[str, Any]:
    req_id = str(uuid.uuid4())
    ticket_number = _generate_support_number()
    email = req.requester_email.strip().lower()

    db.execute(
        """
        INSERT INTO support_requests (
            id, ticket_number, requester_name, requester_email, requester_phone,
            booking_ref, category, subject, description, status
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'OPEN')
        """,
        (
            req_id,
            ticket_number,
            req.requester_name.strip(),
            email,
            req.requester_phone.strip() if req.requester_phone else None,
            req.booking_ref.strip().upper() if req.booking_ref else None,
            req.category,
            req.subject.strip(),
            req.description.strip(),
        ),
    )

    try:
        send_support_status_email(
            recipient=email,
            requester_name=req.requester_name.strip(),
            ticket_number=ticket_number,
            subject_line=req.subject.strip(),
            status_label="OPEN",
            admin_response="We have received your support request. Our team will review it shortly.",
        )
    except Exception:
        # Do not fail ticket creation if SMTP is temporarily unavailable
        pass

    return {
        "id": req_id,
        "ticket_number": ticket_number,
        "status": "OPEN",
        "requester_email": email,
    }


def list_support_requests(status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    if status_filter and status_filter in ("OPEN", "UNDER_PROCESS", "RESOLVED"):
        return db.fetch_all(
            "SELECT * FROM support_requests WHERE status = %s ORDER BY created_at DESC LIMIT 200",
            (status_filter,),
        )
    return db.fetch_all("SELECT * FROM support_requests ORDER BY created_at DESC LIMIT 200")


def update_support_request(request_id: str, req: UpdateSupportStatusRequest, actor_id: str) -> Dict[str, Any]:
    existing = db.fetch_one("SELECT * FROM support_requests WHERE id = %s", (request_id,))
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support request not found.")

    resolved_at = now_iso() if req.status == "RESOLVED" else existing.get("resolved_at")
    resolved_by = actor_id if req.status == "RESOLVED" else existing.get("resolved_by")
    admin_note = req.admin_response.strip() if req.admin_response is not None else existing.get("admin_response")

    db.execute(
        """
        UPDATE support_requests
        SET status = %s, admin_response = %s, resolved_by = %s, resolved_at = %s, updated_at = %s
        WHERE id = %s
        """,
        (req.status, admin_note, resolved_by, resolved_at, now_iso(), request_id),
    )

    db.execute(
        """
        INSERT INTO audit_logs (id, actor_id, action, entity_type, entity_id, metadata)
        VALUES (%s, %s, 'SUPPORT_REQUEST_UPDATED', 'SUPPORT_REQUEST', %s, %s)
        """,
        (str(uuid.uuid4()), actor_id, request_id, json.dumps({"status": req.status, "ticket_number": existing["ticket_number"]})),
    )

    email_sent = False
    if req.send_email:
        send_support_status_email(
            recipient=existing["requester_email"],
            requester_name=existing["requester_name"],
            ticket_number=existing["ticket_number"],
            subject_line=existing["subject"],
            status_label=req.status,
            admin_response=admin_note,
        )
        email_sent = True

    updated = db.fetch_one("SELECT * FROM support_requests WHERE id = %s", (request_id,))
    return {**updated, "email_sent": email_sent}
