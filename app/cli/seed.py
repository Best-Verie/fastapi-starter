"""Create demo users and tickets for local development.

    SEED_USER_PASSWORD='choose-a-long-password' uv run python -m app.cli.seed

Safe to run twice: existing users are skipped, and tickets are only added to an empty table.
The password comes from the environment so no credentials live in the repository.
"""

import os
import sys

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.user import User, UserRole

DEMO_USERS = [
    ("admin@example.com", "Ada Admin", UserRole.ADMIN),
    ("agent@example.com", "Alex Agent", UserRole.AGENT),
    ("member@example.com", "Mo Member", UserRole.MEMBER),
]

DEMO_TICKETS = [
    (
        "Cannot log in to mobile app",
        "Login fails with 'invalid session' after entering the OTP.",
        TicketPriority.HIGH,
        TicketStatus.OPEN,
    ),
    (
        "Loan statement missing March entry",
        "The March repayment is not shown on the downloaded statement.",
        TicketPriority.MEDIUM,
        TicketStatus.IN_PROGRESS,
    ),
    (
        "Update phone number",
        "Member requested a phone number change after losing their SIM.",
        TicketPriority.LOW,
        TicketStatus.RESOLVED,
    ),
]


def main() -> int:
    if get_settings().environment == "production":
        print("Refusing to seed demo data in production.", file=sys.stderr)
        return 1

    password = os.environ.get("SEED_USER_PASSWORD", "")
    if len(password) < 12:
        print("Set SEED_USER_PASSWORD (at least 12 characters).", file=sys.stderr)
        return 1

    with get_session_factory()() as session:
        users: dict[UserRole, User] = {}
        for email, full_name, role in DEMO_USERS:
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    full_name=full_name,
                    password_hash=hash_password(password),
                    role=role,
                )
                session.add(user)
                print(f"created {role.value}: {email}")
            users[role] = user
        session.flush()

        if not session.scalar(select(func.count()).select_from(Ticket)):
            for title, description, priority, status in DEMO_TICKETS:
                session.add(
                    Ticket(
                        title=title,
                        description=description,
                        priority=priority,
                        status=status,
                        created_by_id=users[UserRole.MEMBER].id,
                        assignee_id=(
                            users[UserRole.AGENT].id if status != TicketStatus.OPEN else None
                        ),
                    )
                )
            print(f"created {len(DEMO_TICKETS)} tickets")

        session.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
