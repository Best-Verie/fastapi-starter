from fastapi import APIRouter, Request, Response, status

from app.api.deps import AppSettings, CurrentUser, DbSession, LoginLimiter
from app.core.config import Settings
from app.core.errors import AuthenticationError, RateLimitedError
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.errors import error_responses
from app.schemas.user import UserCreate, UserRead
from app.services.auth import AuthService, IssuedTokens

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, tokens: IssuedTokens, settings: Settings) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=tokens.refresh_token,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        path=settings.refresh_cookie_path,
        httponly=True,  # JavaScript can't read it, so XSS can't steal it
        secure=settings.refresh_cookie_secure,
        samesite="strict",  # not sent on cross-site requests, which blocks CSRF here
    )


def _token_response(tokens: IssuedTokens) -> TokenResponse:
    return TokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(409, 422),
)
def register(data: UserCreate, db: DbSession, settings: AppSettings) -> UserRead:
    user = AuthService(db, settings).register(data)
    return UserRead.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses=error_responses(401, 403, 422, 429),
)
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    limiter: LoginLimiter,
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{data.email.lower()}|{client_ip}"

    retry_after = limiter.retry_after(key)
    if retry_after:
        raise RateLimitedError(
            "Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        tokens = AuthService(db, settings).login(data.email, data.password)
    except AuthenticationError:
        limiter.record_failure(key)
        raise

    limiter.reset(key)
    _set_refresh_cookie(response, tokens, settings)
    return _token_response(tokens)


@router.post("/refresh", response_model=TokenResponse, responses=error_responses(401))
def refresh(
    request: Request, response: Response, db: DbSession, settings: AppSettings
) -> TokenResponse:
    raw = request.cookies.get(settings.refresh_cookie_name)
    tokens = AuthService(db, settings).refresh(raw)
    _set_refresh_cookie(response, tokens, settings)
    return _token_response(tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession, settings: AppSettings) -> Response:
    AuthService(db, settings).logout(request.cookies.get(settings.refresh_cookie_name))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=settings.refresh_cookie_path,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
    )
    return response


@router.get("/me", response_model=UserRead, responses=error_responses(401))
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
