"""
V1 Student Management Router — thin re-export of the module API.
"""

from __future__ import annotations

from app.modules.student_management.api import router

__all__ = ["router"]
