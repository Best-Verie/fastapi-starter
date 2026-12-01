from typing import Literal

from pydantic import EmailStr, Field

from app.schemas.base import ApiSchema


class LoginRequest(ApiSchema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(ApiSchema):
    """The access token goes in the body (kept in memory by the client).
    The refresh token is set as an HttpOnly cookie and never appears in JSON."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - token type, not a secret
    expires_in: int  # seconds
