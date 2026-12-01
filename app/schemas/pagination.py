from math import ceil

from pydantic import Field, computed_field

from app.schemas.base import ApiSchema


class PageParams(ApiSchema):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)  # capped so one request can't dump the table

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page[T](ApiSchema):
    items: list[T]
    total: int
    page: int
    page_size: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def pages(self) -> int:
        return ceil(self.total / self.page_size) if self.total else 0
