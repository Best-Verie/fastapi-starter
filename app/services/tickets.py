"""Ticket business rules and object-level authorization.

Roles:
- member: creates tickets; sees and edits only their own; can change title, description
  and priority while the ticket is open. Cannot change status or assignee.
- agent: sees and edits every ticket, including status and assignee.
- admin: everything an agent can do, plus delete.
"""

from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models.ticket import Ticket, TicketStatus
from app.models.user import User, UserRole
from app.repositories.tickets import TicketRepository
from app.repositories.users import UserRepository
from app.schemas.ticket import TicketCreate, TicketListParams, TicketUpdate

STAFF_ROLES = {UserRole.AGENT, UserRole.ADMIN}
MEMBER_EDITABLE_FIELDS = {"title", "description", "priority"}


class InvalidAssigneeError(AppError):
    status_code = 422
    code = "validation_error"


def is_staff(user: User) -> bool:
    return user.role in STAFF_ROLES


class TicketService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.tickets = TicketRepository(session)
        self.users = UserRepository(session)

    def list(self, params: TicketListParams, user: User) -> tuple[list[Ticket], int]:
        return self.tickets.list(params, created_by_id=None if is_staff(user) else user.id)

    def get(self, ticket_id: int, user: User) -> Ticket:
        ticket = self.tickets.get(ticket_id)
        # 404, not 403, for other people's tickets: don't reveal that the ID exists.
        if ticket is None or (not is_staff(user) and ticket.created_by_id != user.id):
            raise NotFoundError("Ticket not found.")
        return ticket

    def create(self, data: TicketCreate, user: User) -> Ticket:
        ticket = Ticket(
            title=data.title,
            description=data.description,
            priority=data.priority,
            status=TicketStatus.OPEN,
            created_by_id=user.id,
        )
        self.tickets.add(ticket)
        self.session.commit()
        return self._reload(ticket.id)

    def update(self, ticket_id: int, data: TicketUpdate, user: User) -> Ticket:
        ticket = self.get(ticket_id, user)
        changes = data.model_dump(exclude_unset=True, by_alias=False)

        if not is_staff(user):
            forbidden = set(changes) - MEMBER_EDITABLE_FIELDS
            if forbidden:
                raise PermissionDeniedError(
                    f"Members cannot change: {', '.join(sorted(forbidden))}."
                )
            if ticket.status != TicketStatus.OPEN:
                raise ConflictError("Only open tickets can be edited.")

        for field in ("title", "description", "priority", "status"):
            if changes.get(field) is not None:
                setattr(ticket, field, changes[field])

        if "assignee_id" in changes:
            ticket.assignee_id = self._validated_assignee(changes["assignee_id"])

        self.session.commit()
        return self._reload(ticket.id)

    def delete(self, ticket_id: int, user: User) -> None:
        if user.role != UserRole.ADMIN:
            raise PermissionDeniedError("Only admins can delete tickets.")
        ticket = self.get(ticket_id, user)
        self.tickets.delete(ticket)
        self.session.commit()

    def _validated_assignee(self, assignee_id: int | None) -> int | None:
        if assignee_id is None:
            return None
        assignee = self.users.get(assignee_id)
        if assignee is None or not assignee.is_active or not is_staff(assignee):
            raise InvalidAssigneeError(
                "Invalid assignee.",
                field_errors={"assigneeId": "Assignee must be an active agent or admin."},
            )
        return assignee.id

    def _reload(self, ticket_id: int) -> Ticket:
        ticket = self.tickets.get(ticket_id)
        if ticket is None:  # pragma: no cover - just written in this transaction
            raise NotFoundError("Ticket not found.")
        return ticket
