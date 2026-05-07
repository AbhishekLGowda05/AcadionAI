"""
API Router Registry

Aggregates all module routers under /api/v1 prefix.
Registers routers with appropriate tags for OpenAPI documentation.

Router tree (ordered by ERP navigation flow):
  /api/v1/core         → core platform endpoints
  /api/v1/academic     → academic structure (streams, subjects, classes, exams)
  /api/v1/students     → student lifecycle, guardians, documents, reports, bulk ops
  /api/v1/communication→ messaging & notifications (placeholder)
  /api/v1/finance      → invoices, payments (placeholder)
  /api/v1/inventory    → stock & assets (placeholder)
  /api/v1/library      → library management (placeholder)
  /api/v1/transport    → transport routes & tracking (placeholder)
  /api/v1/lms          → learning management (placeholder)
  /api/v1/timetable    → timetable management (placeholder)
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import core_router
from app.api.v1.academic import router as academic_router
from app.api.v1.hr import router as hr_router
from app.api.v1.student_management import router as student_management_router
from app.modules.auth.api.auth_router import router as auth_router
from app.modules.finance.api import router as finance_router
from app.api.v1.communication import router as communication_router
from app.modules.puc.api import router as puc_router
api_router = APIRouter()

# ── 0. Auth ─────────────────────────────────────────────────────────────────
api_router.include_router(
    auth_router,
    prefix="/v1",
    tags=["Auth"],
)

# ── 1. Core Platform ────────────────────────────────────────────────────────
api_router.include_router(
    core_router.router,
    prefix="/v1/core",
    tags=["Core"],
)

# ── 2. Academic Structure ───────────────────────────────────────────────────
api_router.include_router(
    academic_router,
    prefix="/v1",
    tags=["Academic"],
)

# ── 3. Student Management ──────────────────────────────────────────────────
api_router.include_router(
    student_management_router,
    prefix="/v1",
    tags=["Student Management"],
)

# ── 4. HR Module ────────────────────────────────────────────────────────────
api_router.include_router(
    hr_router,
    prefix="/v1",
    tags=["HR"],
)

api_router.include_router(
    finance_router, 
    prefix="/v1/finance", 
    tags=["Finance"],
)

api_router.include_router(
    communication_router,
    prefix="/v1/communication",
    tags=["Communication"],
)

# ── PUC Module ─────────────────────────────────────────────────────────────
api_router.include_router(
    puc_router,
    prefix="/v1/puc",
    tags=["PUC"],
)

# ── 4–10. Future Modules ───────────────────────────────────────────────────
# Register sub-routers here as modules are implemented:
#
#   from app.api.v1.communication import router as communication_router
#   api_router.include_router(communication_router, prefix="/v1/communication", tags=["Communication"])

#   from app.api.v1.inventory import router as inventory_router
#   api_router.include_router(inventory_router, prefix="/v1/inventory", tags=["Inventory"])
#
#   from app.api.v1.library import router as library_router
#   api_router.include_router(library_router, prefix="/v1/library", tags=["Library"])
#
#   from app.api.v1.transport import router as transport_router
#   api_router.include_router(transport_router, prefix="/v1/transport", tags=["Transport"])
#
#   from app.api.v1.lms import router as lms_router
#   api_router.include_router(lms_router, prefix="/v1/lms", tags=["LMS"])
#
#   from app.api.v1.timetable import router as timetable_router
#   api_router.include_router(timetable_router, prefix="/v1/timetable", tags=["Timetable"])
