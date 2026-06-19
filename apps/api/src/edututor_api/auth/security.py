"""Security primitives: password hashing (argon2) + signed session tokens.

Sessions are stateless signed cookies (itsdangerous): the cookie carries the user id
signed with SESSION_SECRET, with an expiry. No server-side session store needed for
S1; if we later need revocation we add a sessions table. Cookies are set httponly +
secure + samesite=lax by the route layer.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from edututor_api.config import settings

_ph = PasswordHasher()
_SESSION_SALT = "iknow.session.v1"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 14  # 14 days


def hash_password(plain: str) -> str:
    return _ph.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, plain)
    except VerifyMismatchError:
        return False
    except Exception:
        # Malformed hash etc. — treat as a failed login, never raise to the caller.
        return False


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt=_SESSION_SALT)


def issue_session(user_id: str) -> str:
    """Return a signed token embedding the user id."""
    return _serializer().dumps({"uid": user_id})


def read_session(token: str) -> str | None:
    """Return the user id from a valid, unexpired token, else None."""
    try:
        data = _serializer().loads(token, max_age=SESSION_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    uid = data.get("uid") if isinstance(data, dict) else None
    return uid if isinstance(uid, str) else None
