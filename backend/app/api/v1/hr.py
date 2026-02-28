"""
V1 HR Router — thin re-export of the HR module API.
"""

from __future__ import annotations

from app.modules.hr.api import router

__all__ = ["router"]
