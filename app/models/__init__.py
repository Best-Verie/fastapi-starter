"""Import every model here so `Base.metadata` knows all tables (Alembic relies on it)."""

from app.models.refresh_token import RefreshToken
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.user import User, UserRole

__all__ = ["RefreshToken", "Ticket", "TicketPriority", "TicketStatus", "User", "UserRole"]
