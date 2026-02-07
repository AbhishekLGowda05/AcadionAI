"""
FastAPI Dependencies — Reusable Injection Points for Route Handlers

All dependencies are designed to be composed via FastAPI's ``Depends()`` mechanism.
They form a chain: auth → module_guard → ai_guard, with each layer adding checks.

Quick imports::

    from app.dependencies import get_current_user, require_role
    from app.dependencies import get_db
    from app.dependencies import require_module
    from app.dependencies import ai_quota_guard
    from app.dependencies import get_pagination_params
"""

from app.dependencies.ai_guard import ai_quota_guard
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.database import get_db
from app.dependencies.module_guard import require_module
from app.dependencies.pagination import get_pagination_params

__all__ = [
    "get_current_user",
    "require_role",
    "get_db",
    "require_module",
    "ai_quota_guard",
    "get_pagination_params",
]
