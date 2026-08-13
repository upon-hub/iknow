"""Create or promote the first administrator.

    uv run python -m edututor_api.scripts.create_admin --email you@example.com

Run once per deployment. Admin cannot be claimed through the public API, so this
(or ``ADMIN_BOOTSTRAP_EMAIL``) is the only way the first one comes into being.

If the address already has an account it is promoted in place, keeping its
password; otherwise a new admin is created and a strong password is printed
once. Either way the account still has to enrol MFA before the console opens.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from edututor_api.auth.models import AccountStatus, Role, utcnow
from edututor_api.auth.service import get_user_by_email, init_auth
from edututor_api.config import settings
from edututor_api.storage import user_db


async def _promote(email: str) -> bool:
    async with user_db.connect() as db:
        cur = await db.execute(
            "UPDATE users SET role = ?, status = ?, updated_at = ? WHERE email = ?",
            (Role.ADMIN.value, AccountStatus.ACTIVE.value, utcnow().isoformat(), email),
        )
        await db.commit()
        return cur.rowcount > 0


async def create_or_promote(
    email: str, *, name: str, password: str | None
) -> tuple[str, str | None]:
    """Return ``(outcome, password)``; password is None when promoting."""

    from edututor_api.admin.models import AdminUserCreate
    from edututor_api.admin.service import create_user

    existing = await get_user_by_email(email)
    if existing is not None:
        await _promote(email)
        return "promoted", None

    _, generated = await create_user(
        AdminUserCreate(
            email=email,
            name=name,
            role=Role.ADMIN,
            password=password,
            send_invite=False,
        )
    )
    return "created", generated


async def bootstrap_from_settings() -> None:
    """Promote ``ADMIN_BOOTSTRAP_EMAIL`` if that account exists.

    Deliberately promotion-only: an env var never mints a new account with a
    password nobody has seen.
    """

    email = (settings.admin_bootstrap_email or "").strip().lower()
    if not email:
        return
    user = await get_user_by_email(email)
    if user is None or user.role == Role.ADMIN:
        return
    await _promote(email)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or promote an iKnow administrator.")
    parser.add_argument("--email", required=True, help="Account email address.")
    parser.add_argument("--name", default="Administrator", help="Display name for a new account.")
    parser.add_argument(
        "--password",
        default=None,
        help="Password for a new account. Omit to have a strong one generated.",
    )
    args = parser.parse_args(argv)

    init_auth(db_path=settings.auth_db_path, secret=settings.session_secret)
    email = args.email.strip().lower()
    outcome, password = asyncio.run(
        create_or_promote(email, name=args.name, password=args.password)
    )

    if outcome == "promoted":
        print(f"Promoted {email} to administrator (password unchanged).")
    else:
        print(f"Created administrator {email}.")
        if password:
            print(f"Temporary password: {password}")
            print("Sign in and change it now — it is not stored anywhere else.")
    print(
        "\nNext: sign in, then enrol MFA at /auth/mfa/enrol. "
        "The admin console stays closed until a second factor is active."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
