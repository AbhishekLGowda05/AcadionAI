"""
Finance Module — Razorpay Service
=====================================
Handles Razorpay order creation and HMAC-SHA256 signature verification.

Credentials are stored encrypted in schools.razorpay_key_id_encrypted
and schools.razorpay_key_secret_encrypted. They are decrypted using
EncryptionService at the moment of use and NEVER logged or returned.

Two-phase online payment flow (handoff Section 12 Online Flow):
  Phase 1 (create-order):
    POST /payments/razorpay/create-order
    → RazorpayService.create_order(invoice)
    → Razorpay returns {order_id, amount_paise, currency}
    → Store gateway_order_id on invoice
    → Return order details to frontend

  Phase 2 (confirm — called by frontend after checkout):
    POST /payments/razorpay/confirm
    → RazorpayService.verify_signature(order_id, payment_id, signature)
    → If invalid: raise PaymentSignatureInvalidError (400)
    → If valid: record payment as pending_webhook (wait for webhook)

  Phase 3 (webhook — Razorpay fires async):
    POST /webhooks/razorpay  (NO JWT — see webhook_router.py)
    → RazorpayWebhookService processes payment.captured event
"""

from __future__ import annotations

import hashlib
import hmac
import json
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.logging import get_logger
from app.infrastructure.encryption import EncryptionService
from app.infrastructure.http_client import HttpClient
from app.modules.finance.exceptions import PaymentSignatureInvalidError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


class RazorpayService:
    """
    Wraps Razorpay API calls. Uses HttpClient for connection pooling,
    retry, and exponential backoff.

    school_id is passed to every method for credential lookup.
    Credentials are decrypted per-call and discarded after use.
    """

    def __init__(self, session: "AsyncSession", http_client: HttpClient) -> None:
        self.session = session
        self.http_client = http_client
        self.enc = EncryptionService()

    # =========================================================================
    # Order Creation
    # =========================================================================

    async def create_order(
        self,
        school_id: int,
        invoice_id: int,
        total_amount: Decimal,
        invoice_number: str,
        currency: str = "INR",
    ) -> dict[str, Any]:
        """
        Create a Razorpay order for an invoice.

        Amount is converted to paise (integer) as Razorpay requires.
        receipt is set to invoice_number for reconciliation.

        Returns:
            {
                "razorpay_order_id": "order_xxx",
                "amount_paise": 605000,
                "currency": "INR",
                "invoice_id": 42,
            }

        Raises:
            RuntimeError: If Razorpay API call fails after retries.
        """
        key_id, key_secret = await self._get_credentials(school_id)

        amount_paise = int(total_amount * 100)
        if amount_paise <= 0:
            raise ValueError(
                f"Invoice {invoice_id} has zero or negative total_amount. "
                f"Cannot create Razorpay order."
            )

        payload = {
            "amount": amount_paise,
            "currency": currency,
            "receipt": invoice_number,
            "notes": {
                "invoice_id": str(invoice_id),
                "school_id": str(school_id),
            },
        }

        response = await self.http_client.post_with_retry(
            url=f"{_RAZORPAY_API_BASE}/orders",
            json=payload,
            auth=(key_id, key_secret),
        )

        razorpay_order_id: str = response["id"]

        logger.info(
            "Created Razorpay order '%s' for invoice_id=%s amount_paise=%d school=%s",
            razorpay_order_id,
            invoice_id,
            amount_paise,
            school_id,
        )

        return {
            "razorpay_order_id": razorpay_order_id,
            "amount_paise": amount_paise,
            "currency": currency,
            "invoice_id": invoice_id,
        }

    # =========================================================================
    # Signature Verification (called by /payments/razorpay/confirm)
    # =========================================================================

    async def verify_signature(
        self,
        school_id: int,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
    ) -> bool:
        """
        Verify the HMAC-SHA256 signature returned by Razorpay checkout.

        Signature algorithm (from Razorpay docs):
            message = order_id + "|" + payment_id
            signature = HMAC-SHA256(key_secret, message)

        Raises:
            PaymentSignatureInvalidError: If signature does not match.

        Returns:
            True if signature is valid (always — raises on invalid).
        """
        _, key_secret = await self._get_credentials(school_id)

        message = f"{razorpay_order_id}|{razorpay_payment_id}"
        expected_signature = hmac.new(
            key_secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(expected_signature, razorpay_signature):
            logger.warning(
                "Razorpay signature INVALID for order='%s' payment='%s' school=%s",
                razorpay_order_id,
                razorpay_payment_id,
                school_id,
            )
            raise PaymentSignatureInvalidError()

        return True

    # =========================================================================
    # Webhook Signature Verification (called by webhook_router — raw body)
    # =========================================================================

    @staticmethod
    def verify_webhook_signature(
        raw_body: bytes,
        signature_header: str,
        webhook_secret: str,
    ) -> bool:
        """
        Verify Razorpay webhook HMAC-SHA256.

        CRITICAL (handoff Rule 8): raw_body MUST be read BEFORE any JSON
        parsing. The webhook router reads raw bytes first, then parses.
        Signature is computed over the raw bytes.

        Args:
            raw_body: Raw request body bytes (read before JSON parsing).
            signature_header: Value of X-Razorpay-Signature header.
            webhook_secret: The school's razorpay_webhook_secret (decrypted).

        Returns:
            True if valid, False if invalid.
        """
        expected = hmac.new(
            webhook_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature_header)

    # =========================================================================
    # Private
    # =========================================================================

    async def _get_credentials(self, school_id: int) -> tuple[str, str]:
        """
        Fetch and decrypt Razorpay credentials from the schools table.

        Returns (key_id, key_secret). Both are decrypted in memory,
        used immediately, and discarded. Never logged.

        Raises:
            RuntimeError: If no Razorpay credentials are configured.
        """
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            """
            SELECT
                razorpay_key_id_encrypted,
                razorpay_key_secret_encrypted
            FROM schools
            WHERE school_id = :school_id
            """
        )
        result = await self.session.execute(stmt, {"school_id": school_id})
        row = result.one_or_none()

        if row is None or not row.razorpay_key_id_encrypted:
            raise RuntimeError(
                f"No Razorpay credentials configured for school_id={school_id}. "
                f"Configure payment credentials before accepting online payments."
            )

        key_id = self.enc.decrypt_payment_key(row.razorpay_key_id_encrypted)
        key_secret = self.enc.decrypt_payment_key(row.razorpay_key_secret_encrypted)
        return key_id, key_secret

    async def _get_webhook_secret(self, school_id: int) -> str:
        """Fetch and decrypt the Razorpay webhook secret."""
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            "SELECT razorpay_webhook_secret_encrypted FROM schools WHERE school_id = :school_id"
        )
        result = await self.session.execute(stmt, {"school_id": school_id})
        row = result.one_or_none()
        if row is None or not row.razorpay_webhook_secret_encrypted:
            raise RuntimeError(
                f"No Razorpay webhook secret for school_id={school_id}."
            )
        return self.enc.decrypt_payment_key(row.razorpay_webhook_secret_encrypted)