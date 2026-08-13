"""Email delivery.

Phase-A design: any SMTP provider (Gmail, Postmark, Amazon SES, etc.) via
smtplib. No queue, no new infrastructure. When SMTP is configured the digest
worker sends real email; when not configured it falls back to the existing
file-only delivery so local development and tests keep working.

Relay settings resolve through ``runtime_config``, so an administrator can fix a
bad host or rotate the password from the console without a redeploy — the
environment stays the fallback.
"""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage

from edututor_api.config import Settings, settings
from edututor_api.services.smtp_health import smtp_configured


async def _resolve_settings() -> Settings:
    """Effective SMTP config: database override first, environment second."""

    try:
        from edututor_api.services.runtime_config import effective_smtp_settings

        return await effective_smtp_settings()
    except Exception:  # noqa: BLE001 — a DB hiccup must not block the environment path
        return settings


async def send_transactional_email(
    *, to_addr: str, subject: str, text_body: str, html_body: str | None = None
) -> None:
    """Send one message via the configured SMTP relay.

    Raises on failure so callers can decide whether to retry, alert, or (in the
    case of password reset) stay silent about it.
    """

    cfg = await _resolve_settings()
    if not smtp_configured(cfg):
        raise RuntimeError("SMTP is not configured; cannot send email.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.smtp_from
    msg["To"] = to_addr
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    def _send() -> None:
        with smtplib.SMTP(cfg.smtp_host or "", cfg.smtp_port, timeout=30) as server:
            if cfg.smtp_tls:
                server.starttls()
            if cfg.smtp_user and cfg.smtp_password:
                server.login(cfg.smtp_user, cfg.smtp_password)
            server.send_message(msg)

    # smtplib is sync; run it in a thread to keep the caller async.
    await asyncio.to_thread(_send)


async def send_digest_email(
    *, to_addr: str, subject: str, text_body: str, html_body: str
) -> None:
    """Send one digest email via the configured SMTP relay."""

    await send_transactional_email(
        to_addr=to_addr, subject=subject, text_body=text_body, html_body=html_body
    )
