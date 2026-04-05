"""
Finance Module — Base Pydantic Schema
======================================

Two foundations used by every finance schema:

    BaseSchema          — Root class for ALL finance Pydantic models.
    PaginatedResponse   — Generic paginated list wrapper.

Pagination contract (matches existing project pattern from pagination.py):
    {
        "total":  120,          # total rows matching the query
        "limit":  20,           # page_size
        "offset": 40,           # (page-1) * page_size
        "items":  [...]         # list of typed response objects
    }
    Field name is "items" (not "data") — aligns with existing codebase.

Decimal serialisation:
    All Decimal fields are serialised as str in JSON responses.
    This prevents floating-point precision loss on the frontend.
    e.g.  Decimal("1234.56") → "1234.56"  (not 1234.5600000001)

ConfigDict:
    from_attributes=True   — ORM mode: construct from SQLAlchemy instances.
    populate_by_name=True  — Accept both alias and field name.
    use_enum_values=True   — Serialise enum.value (plain string) in JSON.
    str_strip_whitespace=True — Trim leading/trailing whitespace on strings.

Usage::

    from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse

    class InvoiceResponse(BaseSchema):
        id: int
        total_amount: Decimal
        ...

    @router.get("/invoices", response_model=PaginatedResponse[InvoiceResponse])
    async def list_invoices(
        pagination: dict = Depends(get_pagination_params), ...
    ):
        invoices, total = await invoice_repo.list_paginated(
            session, school_id=ctx["school_id"],
            limit=pagination["limit"], offset=pagination["offset"],
        )
        return PaginatedResponse(
            total=total,
            limit=pagination["limit"],
            offset=pagination["offset"],
            items=invoices,
        )
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict


T = TypeVar("T")


class BaseSchema(BaseModel):
    """
    Root Pydantic model for all AcadionAI finance schemas.

    Inherit from this for every Create, Update, and Response schema in
    the finance module.  Ensures consistent ORM mode, enum serialisation,
    and Decimal → str conversion across the entire module.

    Do NOT add field definitions here.  This is configuration only.
    """

    model_config = ConfigDict(
        # ORM mode: allow constructing from SQLAlchemy ORM instances
        from_attributes=True,
        # Accept both alias and Python field name during construction
        populate_by_name=True,
        # Serialise enum as .value (plain string), not enum object
        use_enum_values=True,
        # Strip whitespace from all str inputs automatically
        str_strip_whitespace=True,
        # Reject unknown fields on input to prevent mass-assignment
        extra="forbid",
        # Custom JSON serialisers
        json_encoders={
            # Decimal → str prevents float precision loss (e.g. "1234.56")
            Decimal: str,
            # datetime → ISO 8601 with timezone offset
            dt.datetime: lambda v: v.isoformat(),
            # date → ISO 8601 "YYYY-MM-DD"
            dt.date: lambda v: v.isoformat(),
        },
    )


class PaginatedResponse(BaseModel, Generic[T]):
    """
    Generic paginated list response — matches the project's existing
    pagination contract from app/core/pagination.py and get_pagination_params().

    Shape::

        {
            "total":  120,
            "limit":  20,
            "offset": 40,
            "items":  [ ... ]
        }

    Fields:
        total:  Total number of rows matching the query (for frontend page count).
        limit:  Number of items requested (== page_size from pagination params).
        offset: Number of items skipped (== (page-1) * page_size).
        items:  List of typed response objects for this page.

    Example — constructing in a router::

        return PaginatedResponse(
            total=total,
            limit=pagination["limit"],
            offset=pagination["offset"],
            items=results,
        )
    """

    total: int
    limit: int
    offset: int
    items: list[T]

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )