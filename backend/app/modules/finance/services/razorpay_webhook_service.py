"""
Finance Module — Razorpay Webhook Service
==========================================
The "safety net" of the payment integration (handoff Section 13).
A missed webhook = a payment that went through but was never recorded.

Processing order (MUST be followed exactly):
  1. Verify HMAC-SHA256 signature — fail → 400, log CRITICAL
  2. Store entire payload in gateway_webhook_events (status='received')
     Check if event_id already exists → if yes, return 200 (duplicate)
  3. Return 200 immediately — Razorpay retries on non-200 for 24 hours
  4. Process ASYNC in background task:
     payment.captured:
       - Find invoice by gateway_order_id
       - Verify paise amount == invoice.total_amount * 100
       - Record Payment + allocate
       - Update gateway_webhook_events.status = 'processed'
       - Send FCM push to parent
     payment.failed:
       - Update event status = 'processed'
       - Send FCM push: "Payment failed"
     refund.created:
       - Find Refund record, update status = 'processing'
       - Send FCM push: "Refund initiated"

Amount mismatch (rare — Razorpay rounding or multi-currency):
  - Store event with status='amount_mismatch'
  - DO NOT record payment
  - Log CRITICAL — needs human review
  - Return (async task ends)

CRITICAL (handoff Rule 8):
  raw_body MUST be read BEFORE any JSON parsing.
  The webhook router reads raw bytes first, stores them, then parses.
  This class only processes the already-parsed payload dict — raw body
  verification happens in the router.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import text as sa_text

from app.core.logging import get_logger
from app.modules.finance.exceptions import PaymentAmountMismatchError
from app.modules.finance.services.payment_service import PaymentService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")


class RazorpayWebhookService:
    """
    Processes Razorpay webhook events asynchronously after the router
    has already verified the signature and returned 200 to Razorpay.

    The router calls:
      1. verify_and_store() → returns event_id or None if duplicate
      2. process_event_async() as a BackgroundTask
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session

    # =========================================================================
    # Step 2: Store webhook event (called synchronously in router)
    # =========================================================================

    async def store_webhook_event(
        self,
        event_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> tuple[bool, int | None]:
        """
        Store the entire webhook payload in gateway_webhook_events.

        Returns:
            (is_duplicate, db_event_id)
            is_duplicate=True means the event_id already exists → router returns 200
            without queuing background processing.

        Uses INSERT ... ON CONFLICT DO NOTHING for atomic duplicate detection.
        """
        insert_stmt = sa_text(
            """
            INSERT INTO gateway_webhook_events
                (event_id, event_type, gateway, payload, status, received_at)
            VALUES
                (:event_id, :event_type, 'razorpay', CAST(:payload AS jsonb), 'received', NOW())
            ON CONFLICT (gateway, event_id) DO NOTHING
            RETURNING id
            """
        )
        insert_result = await self.session.execute(
            insert_stmt,
            {
                "event_id": event_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
            },
        )
        new_id = insert_result.scalar_one_or_none()
        if new_id is not None:
            return False, int(new_id)

        sel = await self.session.execute(
            sa_text(
                "SELECT id FROM gateway_webhook_events "
                "WHERE gateway = 'razorpay' AND event_id = :event_id"
            ),
            {"event_id": event_id},
        )
        existing_id = sel.scalar_one()
        logger.info(
            "Duplicate Razorpay webhook event_id='%s' — already stored (concurrent insert)",
            event_id,
        )
        return True, int(existing_id)

    # =========================================================================
    # Step 4: Async processing (runs in BackgroundTask AFTER 200 is returned)
    # =========================================================================

    @staticmethod
    async def process_event_async(
        db_event_id: int,
        event_type: str,
        payload: dict[str, Any],
        school_id: int | None = None,
    ) -> None:
        """
        Process the webhook event asynchronously.
        Called as a FastAPI BackgroundTask — Razorpay has already received 200.

        Uses a dedicated DB session; the request-scoped session is closed before
        this task runs.

        Any exception here does NOT affect the 200 response already sent.
        On unhandled failure, logs CRITICAL and marks event as 'failed'.
        """
        from app.db.session import async_session_maker

        async with async_session_maker() as session:
            svc = RazorpayWebhookService(session)
            try:
                if event_type == "payment.captured":
                    await svc._handle_payment_captured(db_event_id, payload, school_id)
                elif event_type == "payment.failed":
                    await svc._handle_payment_failed(db_event_id, payload)
                elif event_type == "refund.created":
                    await svc._handle_refund_created(db_event_id, payload, school_id)
                else:
                    logger.info(
                        "Unhandled Razorpay webhook event_type='%s' db_event_id=%d",
                        event_type,
                        db_event_id,
                    )
                    await svc._mark_event_status(db_event_id, "processed")

            except Exception as exc:
                logger.critical(
                    "RAZORPAY WEBHOOK PROCESSING FAILED db_event_id=%d event_type='%s': %s",
                    db_event_id,
                    event_type,
                    exc,
                    exc_info=True,
                )
                await svc._mark_event_status(db_event_id, "failed", error=str(exc))

    # =========================================================================
    # Event handlers
    # =========================================================================

    async def _handle_payment_captured(
        self,
        db_event_id: int,
        payload: dict[str, Any],
        school_id: int | None = None,
    ) -> None:
        """
        payment.captured — the main success event.

        Steps:
          1. Extract order_id and amount from payload
          2. Find invoice by gateway_order_id
          3. Verify paise amount == invoice.total_amount * 100
             → mismatch: store 'amount_mismatch', log CRITICAL, stop
          4. Record Payment via PaymentService.record_online_payment()
          5. Mark event as 'processed'
          6. Send FCM push to parent (stubbed for Sprint 7)
        """
        entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        razorpay_order_id: str = entity.get("order_id", "")
        razorpay_payment_id: str = entity.get("id", "")
        amount_paise: int = int(entity.get("amount", 0))
        payment_date = datetime.now(tz=timezone.utc).date()

        # Find invoice by gateway_order_id (school_id filter for multi-tenant isolation)
        if school_id is not None:
            stmt = sa_text(
                """
                SELECT id, school_id, student_id, total_amount, academic_year_id
                FROM invoices
                WHERE gateway_order_id = :order_id AND school_id = :school_id
                """
            )
            result = await self.session.execute(
                stmt, {"order_id": razorpay_order_id, "school_id": school_id}
            )
        else:
            # Fallback for legacy events without school_id — log warning
            logger.warning(
                "WEBHOOK: processing payment.captured without school_id filter "
                "gateway_order_id='%s' db_event=%d",
                razorpay_order_id,
                db_event_id,
            )
            stmt = sa_text(
                """
                SELECT id, school_id, student_id, total_amount, academic_year_id
                FROM invoices
                WHERE gateway_order_id = :order_id
                """
            )
            result = await self.session.execute(
                stmt, {"order_id": razorpay_order_id}
            )
        row = result.one_or_none()

        if row is None:
            logger.critical(
                "WEBHOOK: No invoice found for gateway_order_id='%s' db_event=%d",
                razorpay_order_id,
                db_event_id,
            )
            await self._mark_event_status(
                db_event_id, "failed",
                error=f"No invoice for order_id={razorpay_order_id}",
            )
            return

        invoice_id = row.id
        school_id = row.school_id
        student_id = row.student_id
        total_amount = Decimal(str(row.total_amount))
        academic_year_id = row.academic_year_id

        # Amount mismatch check (handoff Section 13 — NEVER auto-record)
        expected_paise = int(total_amount * 100)
        if amount_paise != expected_paise:
            logger.critical(
                "WEBHOOK AMOUNT MISMATCH invoice_id=%d expected=%d received=%d "
                "gateway_payment_id='%s' — NOT recording payment, needs human review",
                invoice_id,
                expected_paise,
                amount_paise,
                razorpay_payment_id,
            )
            await self._mark_event_status(
                db_event_id, "amount_mismatch",
                error=f"Expected {expected_paise} paise, got {amount_paise}",
            )
            return

        # Record payment via PaymentService
        payment_svc = PaymentService(self.session)
        await payment_svc.record_online_payment(
            school_id=school_id,
            invoice_id=invoice_id,
            amount=total_amount,
            gateway_payment_id=razorpay_payment_id,
            gateway_order_id=razorpay_order_id,
            academic_year_id=academic_year_id,
            student_id=student_id,
            payment_date=payment_date,
        )

        await self._mark_event_status(db_event_id, "processed")

        # TODO Sprint 7: send FCM push to parent device
        logger.info(
            "payment.captured processed: invoice=%d payment='%s' amount_paise=%d school=%d",
            invoice_id,
            razorpay_payment_id,
            amount_paise,
            school_id,
        )

    async def _handle_payment_failed(
        self,
        db_event_id: int,
        payload: dict[str, Any],
    ) -> None:
        """
        payment.failed — the payment did not go through.
        No financial record is created. FCM push sent to parent.
        """
        entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        razorpay_payment_id = entity.get("id", "unknown")
        error_description = entity.get("error_description", "Payment failed")

        await self._mark_event_status(db_event_id, "processed")

        # TODO Sprint 7: send FCM push "Payment failed, please try again"
        logger.info(
            "payment.failed processed: payment='%s' reason='%s'",
            razorpay_payment_id,
            error_description,
        )

    async def _handle_refund_created(
        self,
        db_event_id: int,
        payload: dict[str, Any],
        school_id: int | None = None,
    ) -> None:
        """
        refund.created — Razorpay has initiated a refund.
        Find the refund record, update status = 'processing'.
        FCM push to parent: "Refund initiated".
        """
        entity = payload.get("payload", {}).get("refund", {}).get("entity", {})
        razorpay_refund_id = entity.get("id", "")
        razorpay_payment_id = entity.get("payment_id", "")

        # Update refund record status (school_id filter for multi-tenant isolation)
        if school_id is not None:
            stmt = sa_text(
                """
                UPDATE refunds
                SET status = 'processing', gateway_refund_id = :refund_id
                WHERE gateway_payment_id = :payment_id AND school_id = :school_id
                """
            )
            await self.session.execute(
                stmt,
                {
                    "refund_id": razorpay_refund_id,
                    "payment_id": razorpay_payment_id,
                    "school_id": school_id,
                },
            )
        else:
            logger.warning(
                "WEBHOOK: processing refund.created without school_id filter "
                "gateway_payment_id='%s' db_event=%d",
                razorpay_payment_id,
                db_event_id,
            )
            stmt = sa_text(
                """
                UPDATE refunds
                SET status = 'processing', gateway_refund_id = :refund_id
                WHERE gateway_payment_id = :payment_id
                """
            )
            await self.session.execute(
                stmt,
                {
                    "refund_id": razorpay_refund_id,
                    "payment_id": razorpay_payment_id,
                },
            )

        await self._mark_event_status(db_event_id, "processed")

        # TODO Sprint 7: send FCM push "Refund initiated"
        logger.info(
            "refund.created processed: refund='%s' payment='%s'",
            razorpay_refund_id,
            razorpay_payment_id,
        )

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _mark_event_status(
        self,
        db_event_id: int,
        status: str,
        error: str | None = None,
    ) -> None:
        """Update gateway_webhook_events.status after processing."""
        stmt = sa_text(
            """
            UPDATE gateway_webhook_events
            SET status     = :status,
                processed_at = NOW(),
                error_detail = :error
            WHERE id = :event_id
            """
        )
        await self.session.execute(
            stmt,
            {"status": status, "error": error, "event_id": db_event_id},
        )
        await self.session.commit()