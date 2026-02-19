"""
V1 Core Router — thin re-export of the core module API.
"""

from __future__ import annotations

from app.modules.core.api import router

__all__ = ["router"]
