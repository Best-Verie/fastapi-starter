from sqlalchemy import ColumnElement, Select, case, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.ticket import Ticket, TicketPriority
from app.schemas.ticket import TicketListParams

# Priority is stored as text; sort by meaning (low < medium < high), not alphabetically.
_PRIORITY_RANK = case(
    {TicketPriority.LOW.value: 1, TicketPriority.MEDIUM.value: 2, TicketPriority.HIGH.value: 3},
    value=Ticket.priority,
)

_SORT_COLUMNS: dict[str, ColumnElement[object]] = {
    "created_at": Ticket.created_at,  # type: ignore[dict-item]
    "updated_at": Ticket.updated_at,  # type: ignore[dict-item]
    "priority": _PRIORITY_RANK,
}


class TicketRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _with_people(self, stmt: Select[Ticket]) -> Select[Ticket]:
        # One query with JOINs instead of one extra query per ticket (the N+1 problem).
        return stmt.options(joinedload(Ticket.created_by), joinedload(Ticket.assignee))

    def get(self, ticket_id: int) -> Ticket | None:
        stmt = self._with_people(select(Ticket).where(Ticket.id == ticket_id))
        return self.session.scalar(stmt.execution_options(populate_existing=True))

    def list(
        self, params: TicketListParams, *, created_by_id: int | None
    ) -> tuple[list[Ticket], int]:
        """`created_by_id` restricts results to one user's tickets (object-level access)."""
        stmt = select(Ticket)
        if created_by_id is not None:
            stmt = stmt.where(Ticket.created_by_id == created_by_id)
        if params.q:
            stmt = stmt.where(Ticket.title.icontains(params.q, autoescape=True))
        if params.status:
            stmt = stmt.where(Ticket.status == params.status)
        if params.priority:
            stmt = stmt.where(Ticket.priority == params.priority)
        if params.assignee_id is not None:
            stmt = stmt.where(Ticket.assignee_id == params.assignee_id)

        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        column = _SORT_COLUMNS[params.sort.lstrip("-")]
        order = column.desc() if params.sort.startswith("-") else column.asc()
        page_stmt = (
            self._with_people(stmt)
            .order_by(order, Ticket.id.desc())  # tie-breaker keeps pages stable
            .offset(params.offset)
            .limit(params.page_size)
        )
        return list(self.session.scalars(page_stmt).unique()), total

    def add(self, ticket: Ticket) -> Ticket:
        self.session.add(ticket)
        self.session.flush()
        return ticket

    def delete(self, ticket: Ticket) -> None:
        self.session.delete(ticket)
