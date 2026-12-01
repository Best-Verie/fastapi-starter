"""Test fixtures.

Tests run against a real PostgreSQL database (TEST_DATABASE_URL). The schema is built
once per run with the Alembic migrations, so migrations are tested too. Each test runs
inside a transaction that is rolled back afterwards, so tests never see each other's data,
even when the code under test calls `session.commit()`.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.api.deps import get_login_rate_limiter
from app.core.config import get_settings
from app.core.rate_limit import LoginRateLimiter
from app.db.session import get_db, get_engine
from app.main import create_app

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://tickets:tickets@localhost:5432/tickets_test"
)

# Settings are read lazily (first get_settings() call), so setting these here is early enough.
# Clearing the cache anyway protects against an import that read settings too early.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-only-secret-key-that-is-long-enough-1234"
os.environ["REFRESH_COOKIE_SECURE"] = "false"  # TestClient talks plain HTTP
get_settings.cache_clear()
get_engine.cache_clear()


def make_alembic_config() -> Config:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return make_alembic_config()


@pytest.fixture(scope="session")
def engine(alembic_config: Config) -> Iterator[Engine]:
    database = make_url(TEST_DATABASE_URL).database or ""
    if not database.endswith("_test"):
        # Tests downgrade and rebuild the schema. Never point them at a real database.
        raise RuntimeError(f"Refusing to run tests against {database!r}: name must end in _test")

    command.upgrade(alembic_config, "head")
    test_engine = get_engine()
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",  # commit() releases a savepoint only
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def app(db_session: Session) -> FastAPI:
    settings = get_settings()
    application = create_app()
    application.dependency_overrides[get_db] = lambda: db_session
    # Fresh limiter per test so failed logins in one test can't block another.
    limiter = LoginRateLimiter(settings.login_max_failures, settings.login_lockout_minutes * 60)
    application.dependency_overrides[get_login_rate_limiter] = lambda: limiter
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
