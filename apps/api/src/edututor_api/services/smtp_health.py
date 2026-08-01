"""SMTP configuration validation and health-check helpers.

Used at config time to catch missing/invalid SMTP settings, and at runtime by the
health endpoint to report whether email delivery is possible without leaking secrets.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass
from typing import Any

from edututor_api.config import Settings, settings


@dataclass(frozen=True)
class SmtpStatus:
    """Public, credential-free SMTP health report."""

    configured: bool
    reachable: bool
    error: str | None = None
    host: str | None = None
    port: int | None = None
    tls: bool = False
    auth: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "configured": self.configured,
            "reachable": self.reachable,
            "error": self.error,
            "host": self.host,
            "port": self.port,
            "tls": self.tls,
            "auth": self.auth,
        }


def _looks_valid_port(value: int) -> bool:
    return 1 <= value <= 65535


def validate_smtp_config(overrides: Settings | None = None) -> dict[str, str | None]:
    """Return a map of field -> error message for any problems in the SMTP settings.

    Checks presence and shape but does not open network connections. When
    ``overrides`` is provided it is used instead of the global ``settings``
    singleton, which makes unit tests deterministic and avoids import-order bugs.
    """
    cfg = overrides if overrides is not None else settings
    errors: dict[str, str | None] = {
        "smtp_host": None,
        "smtp_port": None,
        "smtp_from": None,
        "smtp_user": None,
        "smtp_password": None,
    }

    host = cfg.smtp_host
    port = cfg.smtp_port
    smtp_from = cfg.smtp_from
    user = cfg.smtp_user
    password = cfg.smtp_password

    if not host:
        errors["smtp_host"] = "SMTP host is not configured"
    elif not isinstance(host, str) or not host.strip():
        errors["smtp_host"] = "SMTP host must be a non-empty string"

    if not _looks_valid_port(port):
        errors["smtp_port"] = f"SMTP port must be 1-65535, got {port}"

    if not smtp_from:
        errors["smtp_from"] = "SMTP from address is not configured"
    elif not isinstance(smtp_from, str) or not smtp_from.strip():
        errors["smtp_from"] = "SMTP from address must be a non-empty string"

    if user and not password:
        errors["smtp_password"] = "SMTP password is required when user is set"
    if password and not user:
        errors["smtp_user"] = "SMTP user is required when password is set"

    return errors


def smtp_configured(overrides: Settings | None = None) -> bool:
    """True only when the minimum required SMTP settings are present and valid."""
    errors = validate_smtp_config(overrides)
    return all(errors[key] is None for key in ("smtp_host", "smtp_port", "smtp_from"))


def check_smtp_reachable(
    timeout: float = 5.0, overrides: Settings | None = None
) -> SmtpStatus:
    """Probe the configured SMTP relay by opening a TCP connection to its port.

    Does not perform TLS or login, so no credentials are exchanged. Returns an
    SmtpStatus suitable for exposing through the health endpoint.
    """
    cfg = overrides if overrides is not None else settings
    config_errors = validate_smtp_config(overrides=cfg)
    if config_errors["smtp_host"] or config_errors["smtp_port"]:
        return SmtpStatus(
            configured=False,
            reachable=False,
            error=config_errors["smtp_host"] or config_errors["smtp_port"],
        )

    host = cfg.smtp_host or ""
    port = cfg.smtp_port

    if not smtp_configured(overrides=cfg):
        return SmtpStatus(
            configured=False,
            reachable=False,
            error=config_errors["smtp_from"] or "SMTP is not fully configured",
            host=host,
            port=port,
            tls=cfg.smtp_tls,
            auth=bool(cfg.smtp_user and cfg.smtp_password),
        )

    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError as exc:
        return SmtpStatus(
            configured=True,
            reachable=False,
            error=f"Could not connect to {host}:{port}: {exc}",
            host=host,
            port=port,
            tls=cfg.smtp_tls,
            auth=bool(cfg.smtp_user and cfg.smtp_password),
        )

    return SmtpStatus(
        configured=True,
        reachable=True,
        host=host,
        port=port,
        tls=cfg.smtp_tls,
        auth=bool(cfg.smtp_user and cfg.smtp_password),
    )
