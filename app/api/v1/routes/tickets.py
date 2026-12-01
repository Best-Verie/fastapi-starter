from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.errors import error_responses
from app.schemas.pagination import Page
from app.schemas.ticket import TicketCreate, TicketListParams, TicketRead, TicketUpdate
from app.services.tickets import TicketService

# Every ticket route needs a logged-in user, so 401 is documented on the whole router.
router = APIRouter(prefix="/tickets", tags=["tickets"], responses=error_responses(401))


@router.get("", response_model=Page[TicketRead], responses=error_responses(422))
def list_tickets(
    params: Annotated[TicketListParams, Query()], db: DbSession, user: CurrentUser
) -> Page[TicketRead]:
    items, total = TicketService(db).list(params, user)
    return Page[TicketRead](
        items=[TicketRead.model_validate(ticket) for ticket in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post(
    "",
    response_model=TicketRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(422),
)
def create_ticket(data: TicketCreate, db: DbSession, user: CurrentUser) -> TicketRead:
    return TicketRead.model_validate(TicketService(db).create(data, user))


@router.get("/{ticket_id}", response_model=TicketRead, responses=error_responses(404))
def get_ticket(ticket_id: int, db: DbSession, user: CurrentUser) -> TicketRead:
    return TicketRead.model_validate(TicketService(db).get(ticket_id, user))


@router.patch(
    "/{ticket_id}",
    response_model=TicketRead,
    responses=error_responses(403, 404, 409, 422),
)
def update_ticket(
    ticket_id: int, data: TicketUpdate, db: DbSession, user: CurrentUser
) -> TicketRead:
    return TicketRead.model_validate(TicketService(db).update(ticket_id, data, user))


@router.delete(
    "/{ticket_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(403, 404),
)
def delete_ticket(ticket_id: int, db: DbSession, user: CurrentUser) -> Response:
    TicketService(db).delete(ticket_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
