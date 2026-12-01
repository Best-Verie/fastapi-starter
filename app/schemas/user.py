from datetime import datetime
from typing import Annotated

from pydantic import EmailStr, Field, StringConstraints

from app.models.user import UserRole
from app.schemas.base import ApiSchema

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
# Length is the rule that matters most. 128 caps the cost of hashing huge inputs.
Password = Annotated[str, Field(min_length=12, max_length=128)]


class UserCreate(ApiSchema):
    email: EmailStr
    full_name: FullName
    password: Password


class UserRead(ApiSchema):
    id: int
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
