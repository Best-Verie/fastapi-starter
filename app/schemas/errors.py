from typing import Any

from pydantic import Field

from app.schemas.base import ApiSchema


class ErrorBody(ApiSchema):
    code: str
    message: str
    field_errors: dict[str, str] = Field(default_factory=dict)
    request_id: str | None = None


class ErrorResponse(ApiSchema):
    """Every error response has this shape, whatever caused it."""

    error: ErrorBody


def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses=` entry documenting the standard error body for each status."""
    return {code: {"model": ErrorResponse} for code in status_codes}
