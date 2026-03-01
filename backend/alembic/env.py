"""
Alembic Migration Environment

Configures Alembic to work with:
- Async SQLAlchemy engine
- Supabase connection string (session mode, port 5432)
- All application models for autogenerate support
"""

# ---------------------------------------------------------------------------
# Model imports — ensure all models are registered with SQLAlchemy's metadata
# so that `alembic revision --autogenerate` can detect them.
# ---------------------------------------------------------------------------
import app.modules.student_management.models  # noqa: F401
