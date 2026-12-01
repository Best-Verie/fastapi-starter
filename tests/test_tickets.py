from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.user import User, UserRole
from tests.factories import auth_headers, create_user

TICKETS = "/api/v1/tickets"

VALID_TICKET = {
    "title": "Cannot log in to mobile app",
    "description": "Login fails with invalid session after OTP.",
    "priority": "high",
}


@pytest.fixture
def member(db_session: Session) -> User:
    return create_user(db_session, email="member@example.com")


@pytest.fixture
def other_member(db_session: Session) -> User:
    return create_user(db_session, email="other@example.com")


@pytest.fixture
def agent(db_session: Session) -> User:
    return create_user(db_session, email="agent@example.com", role=UserRole.AGENT)


@pytest.fixture
def admin(db_session: Session) -> User:
    return create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)


def make_ticket(db: Session, owner: User, **overrides: Any) -> Ticket:
    values: dict[str, Any] = {
        "title": "Loan statement missing March entry",
        "description": "The March repayment is not on the statement.",
        "priority": TicketPriority.MEDIUM,
        "status": TicketStatus.OPEN,
        "created_by_id": owner.id,
    } | overrides
    ticket = Ticket(**values)
    db.add(ticket)
    db.flush()
    return ticket


# --- create ---------------------------------------------------------------------------


def test_create_ticket(client: TestClient, member: User) -> None:
    response = client.post(TICKETS, json=VALID_TICKET, headers=auth_headers(client, member.email))

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "open"
    assert body["priority"] == "high"
    assert body["createdBy"] == {"id": member.id, "fullName": "Member"}
    assert body["assignee"] is None
    assert "createdAt" in body


def test_create_ticket_requires_auth(client: TestClient) -> None:
    assert client.post(TICKETS, json=VALID_TICKET).status_code == 401


def test_create_ticket_validates_fields(client: TestClient, member: User) -> None:
    response = client.post(
        TICKETS,
        json={"title": "abc", "description": "short", "priority": "urgent"},
        headers=auth_headers(client, member.email),
    )

    assert response.status_code == 422
    assert set(response.json()["error"]["fieldErrors"]) == {"title", "description", "priority"}


# --- read and object-level access -------------------------------------------------------


def test_member_sees_only_own_tickets(
    client: TestClient, db_session: Session, member: User, other_member: User
) -> None:
    mine = make_ticket(db_session, member)
    make_ticket(db_session, other_member)

    response = client.get(TICKETS, headers=auth_headers(client, member.email))

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [mine.id]
    assert response.json()["total"] == 1


def test_member_gets_404_for_someone_elses_ticket(
    client: TestClient, db_session: Session, member: User, other_member: User
) -> None:
    theirs = make_ticket(db_session, other_member)

    response = client.get(f"{TICKETS}/{theirs.id}", headers=auth_headers(client, member.email))

    assert response.status_code == 404


def test_agent_sees_all_tickets(
    client: TestClient, db_session: Session, member: User, other_member: User, agent: User
) -> None:
    make_ticket(db_session, member)
    make_ticket(db_session, other_member)

    response = client.get(TICKETS, headers=auth_headers(client, agent.email))

    assert response.json()["total"] == 2


# --- list: filters, search, sort, pagination --------------------------------------------


def test_list_filters_and_search(
    client: TestClient, db_session: Session, member: User, agent: User
) -> None:
    make_ticket(db_session, member, title="Update phone number", status=TicketStatus.RESOLVED)
    make_ticket(db_session, member, title="Phone app crashes on start")
    make_ticket(db_session, member, title="Loan statement wrong")
    headers = auth_headers(client, agent.email)

    by_search = client.get(TICKETS, params={"q": "phone"}, headers=headers).json()
    by_status = client.get(TICKETS, params={"q": "phone", "status": "open"}, headers=headers).json()

    assert by_search["total"] == 2
    assert [t["title"] for t in by_status["items"]] == ["Phone app crashes on start"]


def test_search_treats_wildcards_literally(
    client: TestClient, db_session: Session, member: User
) -> None:
    make_ticket(db_session, member, title="Plain title here")

    response = client.get(TICKETS, params={"q": "%"}, headers=auth_headers(client, member.email))

    assert response.json()["total"] == 0


def test_sort_by_priority_uses_business_order(
    client: TestClient, db_session: Session, member: User
) -> None:
    for priority in (TicketPriority.MEDIUM, TicketPriority.HIGH, TicketPriority.LOW):
        make_ticket(db_session, member, priority=priority)

    response = client.get(
        TICKETS, params={"sort": "-priority"}, headers=auth_headers(client, member.email)
    )

    assert [t["priority"] for t in response.json()["items"]] == ["high", "medium", "low"]


def test_pagination(client: TestClient, db_session: Session, member: User) -> None:
    for _ in range(5):
        make_ticket(db_session, member)

    response = client.get(
        TICKETS, params={"page": 2, "pageSize": 2}, headers=auth_headers(client, member.email)
    )

    body = response.json()
    assert len(body["items"]) == 2
    assert (body["total"], body["page"], body["pageSize"], body["pages"]) == (5, 2, 2, 3)


def test_page_size_is_capped(client: TestClient, member: User) -> None:
    response = client.get(
        TICKETS, params={"pageSize": 1000}, headers=auth_headers(client, member.email)
    )

    assert response.status_code == 422
    assert "pageSize" in response.json()["error"]["fieldErrors"]


# --- update -----------------------------------------------------------------------------


def test_member_can_edit_own_open_ticket(
    client: TestClient, db_session: Session, member: User
) -> None:
    ticket = make_ticket(db_session, member)

    response = client.patch(
        f"{TICKETS}/{ticket.id}",
        json={"title": "Loan statement missing April entry"},
        headers=auth_headers(client, member.email),
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Loan statement missing April entry"
    assert response.json()["description"] == ticket.description  # untouched


def test_member_cannot_change_status(client: TestClient, db_session: Session, member: User) -> None:
    ticket = make_ticket(db_session, member)

    response = client.patch(
        f"{TICKETS}/{ticket.id}",
        json={"status": "resolved"},
        headers=auth_headers(client, member.email),
    )

    assert response.status_code == 403


def test_member_cannot_edit_resolved_ticket(
    client: TestClient, db_session: Session, member: User
) -> None:
    ticket = make_ticket(db_session, member, status=TicketStatus.RESOLVED)

    response = client.patch(
        f"{TICKETS}/{ticket.id}",
        json={"title": "Changed after resolution"},
        headers=auth_headers(client, member.email),
    )

    assert response.status_code == 409


def test_agent_assigns_and_resolves(
    client: TestClient, db_session: Session, member: User, agent: User
) -> None:
    ticket = make_ticket(db_session, member)
    headers = auth_headers(client, agent.email)

    assigned = client.patch(
        f"{TICKETS}/{ticket.id}",
        json={"assigneeId": agent.id, "status": "in_progress"},
        headers=headers,
    )
    unassigned = client.patch(f"{TICKETS}/{ticket.id}", json={"assigneeId": None}, headers=headers)

    assert assigned.status_code == 200
    assert assigned.json()["assignee"] == {"id": agent.id, "fullName": "Agent"}
    assert assigned.json()["status"] == "in_progress"
    assert unassigned.json()["assignee"] is None
    assert unassigned.json()["status"] == "in_progress"  # omitted field left alone


def test_cannot_assign_to_member(
    client: TestClient, db_session: Session, member: User, agent: User
) -> None:
    ticket = make_ticket(db_session, member)

    response = client.patch(
        f"{TICKETS}/{ticket.id}",
        json={"assigneeId": member.id},
        headers=auth_headers(client, agent.email),
    )

    assert response.status_code == 422
    assert "assigneeId" in response.json()["error"]["fieldErrors"]


# --- delete -----------------------------------------------------------------------------


def test_only_admin_can_delete(
    client: TestClient, db_session: Session, member: User, agent: User, admin: User
) -> None:
    ticket = make_ticket(db_session, member)
    url = f"{TICKETS}/{ticket.id}"

    assert client.delete(url, headers=auth_headers(client, member.email)).status_code == 403
    assert client.delete(url, headers=auth_headers(client, agent.email)).status_code == 403
    assert client.delete(url, headers=auth_headers(client, admin.email)).status_code == 204
    assert client.get(url, headers=auth_headers(client, admin.email)).status_code == 404


# --- assignable users -------------------------------------------------------------------


def test_assignable_users_is_staff_only(
    client: TestClient, member: User, agent: User, admin: User
) -> None:
    forbidden = client.get("/api/v1/users/assignable", headers=auth_headers(client, member.email))
    allowed = client.get("/api/v1/users/assignable", headers=auth_headers(client, agent.email))

    assert forbidden.status_code == 403
    assert {u["id"] for u in allowed.json()} == {agent.id, admin.id}
