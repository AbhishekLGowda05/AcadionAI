"""PUC Module — API Router Registration (Phase 10).

All PUC routers registered via defensive import.
"""

from importlib import import_module

from fastapi import APIRouter

from app.core.logging import get_logger

logger = get_logger(__name__)


def _load_router(module_path: str, attr: str = "router") -> APIRouter | None:
    try:
        mod = import_module(module_path)
        return getattr(mod, attr)
    except Exception as exc:  # pragma: no cover
        logger.warning("Skipping PUC router import %s: %s", module_path, exc)
        return None


router = APIRouter()

for _module_path in (
    "app.modules.puc.api.combination_router",
    "app.modules.puc.api.enrollment_router",
    "app.modules.puc.api.attendance_router",
    "app.modules.puc.api.assessment_router",
    "app.modules.puc.api.exam_router",
    "app.modules.puc.api.schedule_router",
    "app.modules.puc.api.report_router",
    # Phase 1
    "app.modules.puc.api.calendar_router",
    "app.modules.puc.api.eligibility_router",
):
    _r = _load_router(_module_path)
    if _r is not None:
        router.include_router(_r)

__all__ = ["router"]
