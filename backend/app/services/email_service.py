import json
import re
import smtplib
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from html import escape
from typing import Any, Dict, Optional

from app.config import settings
from app.db import db
from app.utils.security import now_iso


def _send_smtp(recipient: str, subject: str, html_body: str) -> Optional[str]:
    if not settings.SMTP_USERNAME or not settings.SMTP_PASSWORD:
        if settings.APP_ENV == "production":
            raise RuntimeError("Transactional email delivery is not configured.")
        print(f"[DEV EMAIL] To: {recipient} | Subject: {subject}")
        return None
    from_email = settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME
    domain = from_email.split("@", 1)[1] if "@" in from_email else "ignitehyd.in"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, from_email))
    msg["To"] = recipient
    msg["Reply-To"] = from_email
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=domain)

    plain_text = re.sub(r"<[^>]+>", " ", html_body)
    plain_text = re.sub(r"\s+", " ", plain_text).strip()
    msg.attach(MIMEText(plain_text, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.sendmail(from_email, [recipient], msg.as_string())
    return None


def _send_otp_email_with_copy(recipient: str, subject: str, intro: str, helper: str, otp_code: str) -> None:
    html = f"""
    <div style="font-family:Inter,Arial,sans-serif;background:#09090b;color:#f4f4f5;padding:32px;border-radius:16px;max-width:520px;margin:auto;border:1px solid #27272a;">
      <h2 style="margin:0 0 8px;color:#ffffff;letter-spacing:2px;">IGNITE.HYD</h2>
      <p style="margin:0 0 24px;color:#a1a1aa;font-size:12px;letter-spacing:1px;">ENHANCE THE EXTRAORDINARY .</p>
      <p style="font-size:15px;line-height:1.6;">{escape(intro)}</p>
      <div style="background:#18181b;border:1px solid #f59e0b;border-radius:12px;padding:20px;text-align:center;margin:24px 0;">
        <span style="font-size:34px;font-weight:800;letter-spacing:10px;color:#fbbf24;">{otp_code}</span>
      </div>
      <p style="font-size:13px;color:#a1a1aa;">{escape(helper)}</p>
      <hr style="border:none;border-top:1px solid #27272a;margin:24px 0;" />
      <p style="font-size:11px;color:#71717a;margin:0;">Tech Partner &amp; Powered by <strong style="color:#2dd4bf;">Rudvay Tech</strong> — Powering Intelligent Security</p>
    </div>
    """
    _send_smtp(recipient, subject, html)


def send_otp_email(recipient: str, otp_code: str) -> None:
    _send_otp_email_with_copy(
        recipient=recipient,
        subject=f"{otp_code} is your IGNITE.HYD verification code",
        intro="Use this 6-digit verification code to confirm your email before completing your New Year's Eve ticket payment:",
        helper="This code expires in 10 minutes. If you made a typo in your email, you can edit your email address on the checkout screen.",
        otp_code=otp_code,
    )


def send_recovery_otp_email(recipient: str, otp_code: str) -> None:
    _send_otp_email_with_copy(
        recipient=recipient,
        subject=f"{otp_code} is your IGNITE.HYD ticket recovery code",
        intro="Use this 6-digit verification code to verify your booking email, check your payment status, and download your IGNITE.HYD pass:",
        helper="This code expires in 10 minutes. If you did not request payment verification, you can safely ignore this email.",
        otp_code=otp_code,
    )


def queue_and_send_ticket_email(booking: Dict[str, Any], ticket: Dict[str, Any], origin_url: str) -> str:
    ticket_url = escape(f"{origin_url.rstrip('/')}/tickets/{ticket['id']}?token={booking.get('raw_guest_token', '')}", quote=True)
    buyer_name = escape(str(booking["buyer_name"]))
    booking_ref = escape(str(booking["booking_ref"]))
    ticket_code = escape(str(ticket["ticket_code"]))
    subject = f"Your IGNITE.HYD Pass is Confirmed! Code: {ticket['ticket_code']}"
    html = f"""
    <div style="font-family:Inter,Arial,sans-serif;background:#09090b;color:#f4f4f5;padding:32px;border-radius:16px;max-width:560px;margin:auto;border:1px solid #27272a;">
      <h2 style="margin:0 0 4px;color:#ffffff;letter-spacing:2px;">IGNITE.HYD</h2>
      <p style="margin:0 0 20px;color:#fbbf24;font-size:12px;letter-spacing:1px;">DEC 31ST • NEW YEAR'S EVE • HYDERABAD</p>
      <p style="font-size:15px;">Hi <strong>{buyer_name}</strong>,</p>
      <p style="font-size:14px;color:#d4d4d8;line-height:1.6;">Your booking <strong>{booking_ref}</strong> is confirmed! Present your <strong>Master QR Pass</strong> or 6-digit code at the gate.</p>
      <div style="background:#18181b;border:1px solid #3f3f46;border-radius:12px;padding:20px;margin:20px 0;text-align:center;">
        <div style="font-size:12px;color:#a1a1aa;text-transform:uppercase;letter-spacing:1px;">6-Digit Gate Code</div>
        <div style="font-size:36px;font-weight:800;letter-spacing:8px;color:#fbbf24;margin:8px 0;">{ticket_code}</div>
        <div style="font-size:13px;color:#e4e4e7;">Total Admits: <strong>{ticket['admits_total']} Guest(s)</strong></div>
      </div>
      <div style="text-align:center;margin:24px 0;">
        <a href="{ticket_url}" style="display:inline-block;background:#f59e0b;color:#09090b;font-weight:700;padding:14px 28px;border-radius:10px;text-decoration:none;">View Master QR Pass</a>
      </div>
      <hr style="border:none;border-top:1px solid #27272a;margin:24px 0;" />
      <p style="font-size:11px;color:#71717a;margin:0;">Tech Partner &amp; Powered by <strong style="color:#2dd4bf;">Rudvay Tech</strong> — Powering Intelligent Security</p>
    </div>
    """
    outbox_id = str(uuid.uuid4())
    db.execute(
        """
        INSERT INTO email_outbox (id, booking_id, recipient_email, template_name, subject, payload, status)
        VALUES (%s, %s, %s, %s, %s, %s, 'PENDING')
        """,
        (outbox_id, booking["id"], booking["buyer_email"], "TICKET_CONFIRMED", subject, json.dumps({"ticket_id": ticket["id"]})),
    )
    try:
        _send_smtp(booking["buyer_email"], subject, html)
        db.execute("UPDATE email_outbox SET status = 'SENT', sent_at = %s, attempts = attempts + 1 WHERE id = %s", (now_iso(), outbox_id))
    except Exception as exc:
        db.execute("UPDATE email_outbox SET status = 'FAILED', last_error = %s, attempts = attempts + 1 WHERE id = %s", (str(exc), outbox_id))
    return outbox_id


def prepare_validation_email(
    ticket_id: str,
    validation_type: str,
    quantity: int,
    method: str,
    location: str,
    validated_at: Optional[str] = None,
) -> Dict[str, str]:
    record = db.fetch_one(
        """
        SELECT b.id AS booking_id, b.buyer_name, b.buyer_email, b.booking_ref,
               t.ticket_code, e.title AS event_title
        FROM tickets t
        JOIN bookings b ON b.id = t.booking_id
        JOIN events e ON e.id = t.event_id
        WHERE t.id = %s
        """,
        (ticket_id,),
    )
    if not record:
        raise RuntimeError("Cannot create validation email for a missing ticket.")

    is_food = validation_type == "FOOD"
    subject_label = "Food redemption" if is_food else "Gate entry"
    place_label = "Counter" if is_food else "Gate"
    recipient_name = escape(str(record["buyer_name"]))
    event_title = escape(str(record["event_title"]))
    booking_ref = escape(str(record["booking_ref"]))
    ticket_code = escape(str(record["ticket_code"]))
    safe_location = escape(str(location))
    template = "FOOD_VALIDATED" if is_food else "GATE_VALIDATED"
    subject = f"IGNITE.HYD {subject_label} confirmed · {ticket_code}"
    html = f"""
    <div style="font-family:Arial,sans-serif;background:#09090b;color:#f4f4f5;padding:28px;border-radius:16px;max-width:520px;margin:auto;">
      <h2 style="margin:0 0 16px;color:#fff;">IGNITE.HYD</h2>
      <p>Hi <strong>{recipient_name}</strong>, your {subject_label.lower()} has been recorded.</p>
      <p><strong>Event:</strong> {event_title}<br />
         <strong>Booking:</strong> {booking_ref}<br />
         <strong>Ticket code:</strong> {ticket_code}<br />
         <strong>Quantity:</strong> {quantity}<br />
         <strong>{place_label}:</strong> {safe_location}<br />
         <strong>Method:</strong> {escape(method)}<br />
         <strong>Time:</strong> {escape(validated_at or now_iso())}</p>
    </div>
    """
    outbox_id = str(uuid.uuid4())
    payload = json.dumps(
        {
            "ticket_id": ticket_id,
            "validation_type": validation_type,
            "quantity": quantity,
            "method": method,
            "location": location,
        }
    )
    db.execute(
        """
        INSERT INTO email_outbox (id, booking_id, recipient_email, template_name, subject, payload, status)
        VALUES (%s, %s, %s, %s, %s, %s, 'PENDING')
        """,
        (outbox_id, record["booking_id"], record["buyer_email"], template, subject, payload),
    )
    return {
        "outbox_id": outbox_id,
        "recipient": record["buyer_email"],
        "subject": subject,
        "html": html,
    }


def deliver_outbox_email(outbox_id: str, recipient: str, subject: str, html: str) -> None:
    try:
        _send_smtp(recipient, subject, html)
        db.execute(
            "UPDATE email_outbox SET status = 'SENT', sent_at = %s, attempts = attempts + 1 WHERE id = %s",
            (now_iso(), outbox_id),
        )
    except Exception as exc:
        db.execute(
            "UPDATE email_outbox SET status = 'FAILED', last_error = %s, attempts = attempts + 1 WHERE id = %s",
            (str(exc), outbox_id),
        )


def queue_and_send_validation_email(
    ticket_id: str,
    validation_type: str,
    quantity: int,
    method: str,
    location: str,
    validated_at: Optional[str] = None,
) -> None:
    prepared = prepare_validation_email(
        ticket_id=ticket_id,
        validation_type=validation_type,
        quantity=quantity,
        method=method,
        location=location,
        validated_at=validated_at,
    )
    deliver_outbox_email(
        prepared["outbox_id"],
        prepared["recipient"],
        prepared["subject"],
        prepared["html"],
    )


def send_support_status_email(
    recipient: str,
    requester_name: str,
    ticket_number: str,
    subject_line: str,
    status_label: str,
    admin_response: Optional[str] = None,
) -> None:
    readable_status = {
        "OPEN": "Received (Open)",
        "UNDER_PROCESS": "Under Process",
        "RESOLVED": "Resolved",
    }.get(status_label, status_label)
    badge_color = "#10b981" if status_label == "RESOLVED" else "#f59e0b"
    note_html = (
        f'<div style="background:#18181b;border-left:3px solid {badge_color};padding:14px 16px;margin:16px 0;border-radius:8px;">'
        f'<div style="font-size:11px;color:#a1a1aa;text-transform:uppercase;letter-spacing:1px;margin-bottom:4px;">Support Team Update</div>'
        f'<div style="font-size:14px;color:#f4f4f5;line-height:1.5;">{escape(admin_response)}</div>'
        f'</div>'
        if admin_response
        else ""
    )
    subject = f"[{ticket_number}] Support Update: {readable_status} — IGNITE.HYD"
    html = f"""
    <div style="font-family:Inter,Arial,sans-serif;background:#09090b;color:#f4f4f5;padding:32px;border-radius:16px;max-width:560px;margin:auto;border:1px solid #27272a;">
      <h2 style="margin:0 0 4px;color:#ffffff;letter-spacing:2px;">IGNITE.HYD SUPPORT</h2>
      <p style="margin:0 0 20px;color:#fbbf24;font-size:12px;letter-spacing:1px;">TICKET {escape(ticket_number)} • {escape(readable_status.upper())}</p>
      <p style="font-size:15px;">Hi <strong>{escape(requester_name)}</strong>,</p>
      <p style="font-size:14px;color:#d4d4d8;line-height:1.6;">
        Your support request (<strong>{escape(subject_line)}</strong>) is currently marked as
        <strong style="color:{badge_color};">{escape(readable_status)}</strong>.
      </p>
      {note_html}
      <p style="font-size:13px;color:#a1a1aa;line-height:1.6;">
        Need further help? Write to <a href="mailto:contact@ignitehyd.in" style="color:#fbbf24;">contact@ignitehyd.in</a>
        with your ticket number <strong>{escape(ticket_number)}</strong>. Do not reply to this automated no-reply email.
      </p>
      <hr style="border:none;border-top:1px solid #27272a;margin:24px 0;" />
      <p style="font-size:11px;color:#71717a;margin:0;">Built by <strong style="color:#2dd4bf;">Rudvay Tech</strong> — Powering Intelligent Security</p>
    </div>
    """
    _send_smtp(recipient, subject, html)
