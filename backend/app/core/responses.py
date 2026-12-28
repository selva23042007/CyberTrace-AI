"""Helpers for constructing consistent API response envelopes."""

from __future__ import annotations

from typing import Any

from app.core.logging import request_id_var
from app.schemas.common import ApiResponse, PaginationMeta, ResponseMeta


def ok[T](data: T, message: str | None = None) -> ApiResponse[T]:
    return ApiResponse[T](
        success=True,
        data=data,
        message=message,
        meta=ResponseMeta(request_id=request_id_var.get()),
    )


def paginated(
    items: list[Any],
    *,
    total: int,
    page: int,
    page_size: int,
) -> ApiResponse[dict[str, Any]]:
    total_pages = max(1, (total + page_size - 1) // page_size) if page_size > 0 else 1
    return ApiResponse[dict[str, Any]](
        success=True,
        data={
            "items": items,
            "pagination": PaginationMeta(
                total=total,
                page=page,
                page_size=page_size,
                total_pages=total_pages,
            ).model_dump(),
        },
        meta=ResponseMeta(request_id=request_id_var.get()),
    )
