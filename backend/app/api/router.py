"""
API Router Registry

Aggregates all module routers under /api/v1 prefix.
Registers routers with appropriate tags for OpenAPI documentation.

Router tree:
  /api/v1/health       → health router (no auth)
  /api/v1/webhooks     → webhook router (signature-verified, no JWT)
  /api/v1/auth         → auth-related endpoints
  /api/v1/schools      → school management (super_admin)
  /api/v1/students     → student CRUD (requires "academics" module)
  /api/v1/teachers     → teacher CRUD (requires "academics" module)
  /api/v1/classes      → class management (requires "academics" module)
  /api/v1/attendance   → attendance (requires "academics" module)
  /api/v1/finance      → invoices, payments (requires "finance" module)
  /api/v1/timetable    → timetable CRUD (requires "timetable" module)
  /api/v1/ai           → AI features (requires specific AI feature flags)
  /api/v1/admin        → admin operations (module toggles, quota management)
  /api/v1/reports      → reporting endpoints
  /api/v1/files        → file upload/download (R2)
"""

from __future__ import annotations
from fastapi import APIRouter
from app.api.v1 import  core_router
from app.api.v1.academic import router as academic_router


api_router = APIRouter()

# -- Core Platform -----------------------------------------------------------
api_router.include_router(
    core_router.router,
    prefix="/v1/core",
    tags=["Core"],
)

# -- Academic Structure ------------------------------------------------------
api_router.include_router(academic_router, prefix="/v1", tags=["Academic"])

# -----------------------------------------------------------------------
# Register sub-routers here as modules are implemented, e.g.:
#
#   from app.api.v1 import students, teachers, finance
#   api_router.include_router(students.router, prefix="/v1/students", tags=["Students"])
#   api_router.include_router(teachers.router, prefix="/v1/teachers", tags=["Teachers"])
#   api_router.include_router(finance.router,  prefix="/v1/finance",  tags=["Finance"])
# -----------------------------------------------------------------------
