from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.user import UserRole
from tests.factories import DEFAULT_PASSWORD, auth_headers, create_user

AUTH = "/api/v1/auth"


def test_register_creates_member(client: TestClient) -> None:
    response = client.post(
        f"{AUTH}/register",
        json={"email": "New@Example.com", "fullName": "  New User ", "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new@example.com"
    assert body["fullName"] == "New User"
    assert body["role"] == "member"
    assert "password" not in response.text.lower()


def test_register_duplicate_email_returns_field_error(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="taken@example.com")

    response = client.post(
        f"{AUTH}/register",
        json={"email": "TAKEN@example.com", "fullName": "X", "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 409
    assert response.json()["error"]["fieldErrors"] == {"email": "Email already registered."}


def test_register_rejects_short_password(client: TestClient) -> None:
    response = client.post(
        f"{AUTH}/register",
        json={"email": "a@example.com", "fullName": "A", "password": "short"},
    )

    assert response.status_code == 422
    assert "password" in response.json()["error"]["fieldErrors"]


def test_login_returns_access_token_and_refresh_cookie(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="member@example.com")

    response = client.post(
        f"{AUTH}/login", json={"email": "member@example.com", "password": DEFAULT_PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["tokenType"] == "bearer"
    cookie = response.headers["set-cookie"].lower()
    assert "refresh_token=" in cookie
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "refresh_token" not in response.json()


def test_login_wrong_password_and_unknown_email_look_the_same(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="member@example.com")

    wrong_password = client.post(
        f"{AUTH}/login", json={"email": "member@example.com", "password": "nope-nope-nope"}
    )
    unknown_email = client.post(
        f"{AUTH}/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]


def test_disabled_account_cannot_log_in(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="off@example.com", is_active=False)

    response = client.post(
        f"{AUTH}/login", json={"email": "off@example.com", "password": DEFAULT_PASSWORD}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_disabled"


def test_login_is_rate_limited_after_repeated_failures(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="member@example.com")
    payload = {"email": "member@example.com", "password": "wrong-password-x"}

    for _ in range(get_settings().login_max_failures):
        assert client.post(f"{AUTH}/login", json=payload).status_code == 401

    blocked = client.post(
        f"{AUTH}/login", json={"email": "member@example.com", "password": DEFAULT_PASSWORD}
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_me_requires_token(client: TestClient) -> None:
    response = client.get(f"{AUTH}/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_returns_current_user(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="agent@example.com", role=UserRole.AGENT)

    response = client.get(f"{AUTH}/me", headers=auth_headers(client, "agent@example.com"))

    assert response.status_code == 200
    assert response.json()["role"] == "agent"


def test_expired_access_token_is_rejected(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "type": "access",
            "iss": settings.jwt_issuer,
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "exp": datetime.now(UTC) - timedelta(hours=1),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )

    response = client.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Access token expired."


def test_token_signed_with_other_key_is_rejected(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    forged = jwt.encode(
        {
            "sub": str(user.id),
            "type": "access",
            "iss": get_settings().jwt_issuer,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "attacker-key-attacker-key-attacker-key",
        algorithm="HS256",
    )

    response = client.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {forged}"})

    assert response.status_code == 401


def test_refresh_rotates_token(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="member@example.com")
    client.post(f"{AUTH}/login", json={"email": "member@example.com", "password": DEFAULT_PASSWORD})
    first_cookie = client.cookies.get("refresh_token")

    response = client.post(f"{AUTH}/refresh")

    assert response.status_code == 200
    assert response.json()["accessToken"]
    assert client.cookies.get("refresh_token") != first_cookie


def test_reusing_old_refresh_token_revokes_the_family(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="member@example.com")
    client.post(f"{AUTH}/login", json={"email": "member@example.com", "password": DEFAULT_PASSWORD})
    stolen = client.cookies.get("refresh_token")
    assert stolen is not None
    assert client.post(f"{AUTH}/refresh").status_code == 200
    current = client.cookies.get("refresh_token")

    client.cookies.set("refresh_token", stolen, path="/api/v1/auth")
    replay = client.post(f"{AUTH}/refresh")
    assert replay.status_code == 401

    # The legitimate (newest) token is now revoked too.
    client.cookies.set("refresh_token", current or "", path="/api/v1/auth")
    assert client.post(f"{AUTH}/refresh").status_code == 401


def test_refresh_without_cookie_is_rejected(client: TestClient) -> None:
    assert client.post(f"{AUTH}/refresh").status_code == 401


def test_logout_revokes_refresh_token(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="member@example.com")
    client.post(f"{AUTH}/login", json={"email": "member@example.com", "password": DEFAULT_PASSWORD})
    token = client.cookies.get("refresh_token")
    assert token is not None

    assert client.post(f"{AUTH}/logout").status_code == 204

    client.cookies.set("refresh_token", token, path="/api/v1/auth")
    assert client.post(f"{AUTH}/refresh").status_code == 401
