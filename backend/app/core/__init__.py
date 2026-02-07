"""
Core Module — Configuration, Security, Constants, Logging & Shared Utilities

This package provides the foundation that every other module depends on.
Import the singletons and helpers you need::

    from app.core.config import settings
    from app.core.logging import get_logger
    from app.core.security import verify_supabase_jwt, encrypt_sensitive_data
    from app.core.exceptions import ModuleNotEnabledError
    from app.core.constants import CACHE_TTL_SCHOOL_CONFIG
"""
