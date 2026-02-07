"""
Pagination Query Parameter Dependency

Validates and normalises ``page`` and ``page_size`` query parameters.

Guardrails:
    - ``page`` ≥ 1 (no zero or negative pages).
    - ``page_size`` between 1 and 100 (prevents abuse — requesting 1 M rows).
    - Returns a dict with ``page``, ``page_size``, ``offset``, and ``limit``
      pre-calculated for direct use in SQL queries.

Usage::

    from app.dependencies.pagination import get_pagination_params

    @router.get("/students")
    async def list_students(
        pagination: dict = Depends(get_pagination_params),
        db: AsyncSession = Depends(get_db),
    ):
        offset = pagination["offset"]
        limit = pagination["limit"]
        result = await db.execute(
            select(Student).offset(offset).limit(limit)
        )
"""

from __future__ import annotations

from app.core.constants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, MIN_PAGE_SIZE

from fastapi import Query


def get_pagination_params(
    page: int = Query(
        default=1,
        ge=1,
        description="Page number (1-indexed)",
    ),
    page_size: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=MIN_PAGE_SIZE,
        le=MAX_PAGE_SIZE,
        description=f"Items per page (max {MAX_PAGE_SIZE})",
    ),
) -> dict[str, int]:
    """
    Validate pagination query parameters and compute SQL offset/limit.

    FastAPI's ``Query()`` handles validation automatically via Pydantic:
    - ``page < 1`` → 422 Unprocessable Entity
    - ``page_size < 1`` or ``page_size > 100`` → 422 Unprocessable Entity

    Args:
        page: Page number (1-indexed, minimum 1).
        page_size: Number of items per page (1–100, default 20).

    Returns:
        Dict with keys::

            {
                "page": 2,
                "page_size": 20,
                "offset": 20,   # (page - 1) * page_size
                "limit": 20,    # same as page_size
            }
    """
    return {
        "page": page,
        "page_size": page_size,
        "offset": (page - 1) * page_size,
        "limit": page_size,
    }
