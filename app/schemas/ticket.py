from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.models.ticket import TicketPriority, TicketStatus
from app.schemas.base import ApiSchema
from app.schemas.pagination import PageParams

# Same limits as the React form, so client and server agree on what's valid.
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=120)]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)
]

TicketSort = Literal[
    "created_at", "-created_at", "updated_at", "-updated_at", "priority", "-priority"
]


class TicketCreate(ApiSchema):
    title: Title
    description: Description
    priority: TicketPriority = TicketPriority.MEDIUM


class TicketUpdate(ApiSchema):
    """PATCH body. Only fields present in the JSON are changed (see `model_fields_set`),
    so `{"assigneeId": null}` unassigns while omitting `assigneeId` leaves it alone."""

    title: Title | None = None
    description: Description | None = None
    priority: TicketPriority | None = None
    status: TicketStatus | None = None
    assignee_id: int | None = None


class UserSummary(ApiSchema):
    id: int
    full_name: str


class TicketRead(ApiSchema):
    id: int
    title: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    created_by: UserSummary
    assignee: UserSummary | None
    created_at: datetime
    updated_at: datetime


class TicketListParams(PageParams):
    q: str | None = Field(default=None, max_length=100, description="Search in title")
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assignee_id: int | None = None
    sort: TicketSort = "-created_at"
