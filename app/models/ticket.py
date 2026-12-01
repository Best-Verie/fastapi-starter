from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.user import User


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


class TicketPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def _string_enum(enum: type[StrEnum], name: str) -> Enum:
    # Stored as VARCHAR + CHECK constraint, not a native PostgreSQL ENUM type:
    # adding a value later is a simple constraint change instead of ALTER TYPE.
    return Enum(
        enum,
        native_enum=False,
        length=20,
        create_constraint=True,
        name=name,
        values_callable=lambda e: [member.value for member in e],
    )


class Ticket(TimestampMixin, Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[TicketStatus] = mapped_column(
        _string_enum(TicketStatus, "ticket_status"), default=TicketStatus.OPEN, index=True
    )
    priority: Mapped[TicketPriority] = mapped_column(
        _string_enum(TicketPriority, "ticket_priority"), default=TicketPriority.MEDIUM
    )
    created_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    assignee_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    # lazy="raise": touching a relationship that wasn't loaded explicitly is an error,
    # which surfaces N+1 queries in tests instead of in production.
    created_by: Mapped[User] = relationship(foreign_keys=[created_by_id], lazy="raise")
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id], lazy="raise")

    def __repr__(self) -> str:
        return f"Ticket(id={self.id!r}, status={self.status!r})"
