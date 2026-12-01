"""Auth business rules. Each public method is one transaction (it commits on success)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User, UserRole
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.repositories.users import UserRepository
from app.schemas.user import UserCreate

INVALID_CREDENTIALS = "Invalid email or password."


class AccountDisabledError(AppError):
    status_code = 403
    code = "account_disabled"


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    expires_in: int
    refresh_token: str


class AuthService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)

    def register(self, data: UserCreate) -> User:
        if self.users.get_by_email(data.email) is not None:
            raise ConflictError(
                "Email already registered.", field_errors={"email": "Email already registered."}
            )
        user = User(
            email=data.email,
            full_name=data.full_name,
            password_hash=hash_password(data.password),
            role=UserRole.MEMBER,  # self-registration never grants staff roles
        )
        try:
            self.users.add(user)
            self.session.commit()
        except IntegrityError as exc:  # lost a race with a concurrent registration
            self.session.rollback()
            raise ConflictError(
                "Email already registered.", field_errors={"email": "Email already registered."}
            ) from exc
        return user

    def login(self, email: str, password: str) -> IssuedTokens:
        user = self.users.get_by_email(email)
        is_valid, new_hash = verify_password(password, user.password_hash if user else None)
        if user is None or not is_valid:
            raise AuthenticationError(INVALID_CREDENTIALS)
        if not user.is_active:
            raise AccountDisabledError("This account is disabled.")
        if new_hash is not None:
            user.password_hash = new_hash  # hashing parameters were upgraded

        tokens = self._issue(user, family_id=uuid.uuid4().hex)
        self.session.commit()
        return tokens

    def refresh(self, raw_refresh_token: str | None) -> IssuedTokens:
        if not raw_refresh_token:
            raise AuthenticationError("Missing refresh token.")

        now = datetime.now(UTC)
        stored = self.refresh_tokens.get_by_hash_for_update(hash_refresh_token(raw_refresh_token))
        if stored is None:
            raise AuthenticationError("Invalid refresh token.")

        if stored.revoked_at is not None:
            # A revoked token came back: someone is replaying a stolen token.
            # Kill the whole family so the attacker's copy stops working too.
            self.refresh_tokens.revoke_family(stored.family_id, now)
            self.session.commit()
            raise AuthenticationError("Refresh token reuse detected. Please log in again.")

        if stored.expires_at <= now:
            raise AuthenticationError("Refresh token expired. Please log in again.")

        user = self.users.get(stored.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid refresh token.")

        stored.revoked_at = now
        tokens = self._issue(user, family_id=stored.family_id)
        self.session.commit()
        return tokens

    def logout(self, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token:
            return
        stored = self.refresh_tokens.get_by_hash_for_update(hash_refresh_token(raw_refresh_token))
        if stored is not None:
            self.refresh_tokens.revoke_family(stored.family_id, datetime.now(UTC))
            self.session.commit()

    def _issue(self, user: User, family_id: str) -> IssuedTokens:
        raw_refresh = generate_refresh_token()
        self.refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_refresh_token(raw_refresh),
                family_id=family_id,
                expires_at=datetime.now(UTC) + timedelta(days=self.settings.refresh_token_ttl_days),
            )
        )
        return IssuedTokens(
            access_token=create_access_token(
                user_id=user.id, role=user.role.value, settings=self.settings
            ),
            expires_in=self.settings.access_token_ttl_minutes * 60,
            refresh_token=raw_refresh,
        )
