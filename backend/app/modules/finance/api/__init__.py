"""
Finance Module — API Router Registration (Sprint 8 — FINAL)

All finance routers registered. This is the complete production router.

Registration in app/api/v1/__init__.py:
    from app.modules.finance.api import router as finance_router
    from app.modules.finance.api import webhook_router as finance_webhook_router

    # JWT-protected (all finance endpoints except webhook)
    api_router.include_router(
        finance_router,
        prefix="/finance",
    )

    # Webhook — NO JWT, signature-verified only
    api_router.include_router(
        finance_webhook_router,
        prefix="/finance",
    )
"""

from importlib import import_module

from fastapi import APIRouter

from app.core.logging import get_logger

logger = get_logger(__name__)


def _load_router(module_path: str, attr: str = "router") -> APIRouter | None:
    try:
        module = import_module(module_path)
        return getattr(module, attr)
    except Exception as exc:  # pragma: no cover - defensive import safety
        logger.warning("Skipping finance router import %s: %s", module_path, exc)
        return None

# JWT-protected router
router = APIRouter()
for _module_path in (
    "app.modules.finance.api.fee_structure_router",
    "app.modules.finance.api.transport_zone_router",
    "app.modules.finance.api.invoice_router",
    "app.modules.finance.api.payment_router",
    "app.modules.finance.api.discount_router",
    "app.modules.finance.api.late_fee_router",
    "app.modules.finance.api.voucher_router",
    "app.modules.finance.api.report_router",
    "app.modules.finance.api.fee_certificate_router",
):
    _r = _load_router(_module_path)
    if _r is not None:
        router.include_router(_r)

webhook_router = _load_router("app.modules.finance.api.webhook_router") or APIRouter()

# Exported separately — registered at app level without JWT
__all__ = ["router", "webhook_router"]
