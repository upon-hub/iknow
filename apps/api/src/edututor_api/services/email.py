"""Email delivery for the Saturday digest.

Phase-A design: any SMTP provider (Gmail, Postmark, Amazon SES, etc.) via
smtplib. No queue, no new infrastructure. When SMTP is configured the digest
worker sends real email; when not configured it falls back to the existing
file-only delivery so local development and tests keep working.
"""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from edututor_api.config import settings
from edututor_api.services.smtp_health import smtp_configured


async def send_digest_email(
    *, to_addr: str, subject: str, text_body: str, html_body: str
) -> None:
    """Send one digest email via the configured SMTP relay.

    Raises on failure so callers can decide whether to retry or alert.
    """
    await send_email(to_addr=to_addr, subject=subject, text_body=text_body, html_body=html_body)


async def send_email(
    *, to_addr: str, subject: str, text_body: str, html_body: str | None = None
) -> None:
    """Send one email via the configured SMTP relay.

    Raises on failure so callers can decide whether to retry or alert.
    """
    if not smtp_configured():
        raise RuntimeError("SMTP is not configured; cannot send email.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to_addr
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    def _send() -> None:
        with smtplib.SMTP(settings.smtp_host or "", settings.smtp_port, timeout=30) as server:
            if settings.smtp_tls:
                server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)

    # smtplib is sync; run it in a thread to keep the caller async.
    import asyncio

    await asyncio.to_thread(_send)
