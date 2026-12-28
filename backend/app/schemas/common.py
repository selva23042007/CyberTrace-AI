"""Standard API envelope and pagination schemas."""

from __future__ import annotations

from pydantic import BaseModel


class ResponseMeta(BaseModel):
    request_id: str | None = None


class PaginationMeta(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int


class ApiResponse[T](BaseModel):
    success: bool = True
    data: T
    message: str | None = None
    meta: ResponseMeta = ResponseMeta()


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: object | None = None


class ErrorResponse(BaseModel):
    success: bool = False
    error: ErrorDetail
    meta: ResponseMeta = ResponseMeta()
