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

from fastapi import APIRouter

from app.modules.finance.api.discount_router import router as discount_router
from app.modules.finance.api.fee_structure_router import router as fee_structure_router
from app.modules.finance.api.invoice_router import router as invoice_router
from app.modules.finance.api.late_fee_router import router as late_fee_router
from app.modules.finance.api.payment_router import router as payment_router
from app.modules.finance.api.report_router import router as report_router
from app.modules.finance.api.transport_zone_router import router as transport_zone_router
from app.modules.finance.api.voucher_router import router as voucher_router
from app.modules.finance.api.webhook_router import router as webhook_router

# JWT-protected router
router = APIRouter()
router.include_router(fee_structure_router)
router.include_router(transport_zone_router)
router.include_router(invoice_router)
router.include_router(payment_router)
router.include_router(discount_router)
router.include_router(late_fee_router)
router.include_router(voucher_router)
router.include_router(report_router)

# Exported separately — registered at app level without JWT
__all__ = ["router", "webhook_router"]