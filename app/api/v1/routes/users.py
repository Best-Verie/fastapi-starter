from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import DbSession, require_roles
from app.models.user import User, UserRole
from app.schemas.errors import error_responses
from app.schemas.ticket import UserSummary

router = APIRouter(prefix="/users", tags=["users"])

staff_only = Depends(require_roles(UserRole.AGENT, UserRole.ADMIN))


@router.get(
    "/assignable",
    response_model=list[UserSummary],
    dependencies=[staff_only],
    responses=error_responses(401, 403),
    summary="Active agents and admins (for the ticket assignee picker)",
)
def list_assignable_users(db: DbSession) -> list[UserSummary]:
    stmt = (
        select(User)
        .where(User.is_active.is_(True), User.role.in_([UserRole.AGENT, UserRole.ADMIN]))
        .order_by(User.full_name)
    )
    return [UserSummary.model_validate(user) for user in db.scalars(stmt)]
