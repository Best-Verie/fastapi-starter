"""Password hashing and token helpers. No database access here."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings
from app.core.errors import AuthenticationError

# Argon2id with pwdlib's recommended parameters.
_password_hasher = PasswordHash.recommended()

# Verified against when the email is unknown, so "no such user" and "wrong password"
# take the same time and can't be told apart by response timing.
_DUMMY_HASH = _password_hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, str | None]:
    """Returns (is_valid, new_hash). new_hash is set when the stored hash uses outdated
    parameters and should be replaced."""
    if password_hash is None:
        _password_hasher.verify(password, _DUMMY_HASH)
        return False, None
    return _password_hasher.verify_and_update(password, password_hash)


@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: int
    role: str


def create_access_token(*, user_id: int, role: str, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(
        payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],  # never trust the token's own "alg" header
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token.") from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid access token.")
    try:
        return AccessTokenClaims(user_id=int(payload["sub"]), role=str(payload.get("role")))
    except ValueError as exc:
        raise AuthenticationError("Invalid access token.") from exc


def generate_refresh_token() -> str:
    """Opaque random token. Only its hash is stored in the database."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    # SHA-256 is enough here: the token is 256 random bits, so it can't be brute-forced.
    # Passwords are different (low entropy) and need a slow hash like Argon2.
    return hashlib.sha256(token.encode()).hexdigest()
