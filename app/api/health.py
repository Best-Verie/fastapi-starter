import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ServiceUnavailableError
from app.db.session import get_db
from app.schemas.errors import ErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
def health() -> HealthResponse:
    """200 while the process is up. Does not check dependencies, so a database outage
    doesn't make the orchestrator restart healthy app containers."""
    return HealthResponse(status="ok")


@router.get(
    "/health/ready",
    response_model=HealthResponse,
    responses={503: {"model": ErrorResponse}},
    summary="Readiness probe",
)
def ready(db: Annotated[Session, Depends(get_db)]) -> HealthResponse:
    """200 only when the app can reach its dependencies. Send traffic only when ready."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("Readiness check failed: database unreachable")
        raise ServiceUnavailableError("Database is not reachable.") from exc
    return HealthResponse(status="ready")
