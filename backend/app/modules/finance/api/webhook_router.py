"""
Finance Module — Razorpay Webhook Router
==========================================
CRITICAL: This router has NO JWT authentication.
Razorpay cannot send a JWT. Authentication is via HMAC-SHA256 signature.

Processing order (MUST be followed exactly — handoff Section 13):
  1. Read raw_body FIRST (before any JSON parsing — Rule 8)
  2. Get X-Razorpay-Signature header
  3. Get school webhook secret (via school lookup from payload)
  4. Verify HMAC-SHA256 signature → fail: 400, log CRITICAL
  5. Store payload in gateway_webhook_events
     → duplicate: return 200 immediately
  6. Return 200 immediately (Razorpay retries on non-200 for 24 hours)
  7. Process ASYNC via BackgroundTask (after 200 is sent)

Rule 8 violation example (WRONG):
    async def webhook(payload: dict = Body(...)):  # FastAPI parses first → raw body gone
Rule 8 correct pattern:
    async def webhook(request: Request):
        raw_body = await request.body()  # FIRST
        payload = json.loads(raw_body)   # THEN parse

This router is registered WITHOUT the finance module dependency.
It must be registered at the app level with no_jwt=True.
"""

from __future__ import annotations

import json
from typing import Annotated, TypeAlias 

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.modules.finance.services.razorpay_service import RazorpayService
from app.modules.finance.services.razorpay_webhook_service import (
    RazorpayWebhookService,
)

# NOTE: No require_module(), no get_current_user() — this endpoint is public.
# Authentication is HMAC-SHA256 only.
router = APIRouter(prefix="/webhooks", tags=["Finance — Webhooks"])

logger = get_logger(__name__)
DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]


@router.post(
    "/razorpay",
    status_code=status.HTTP_200_OK,
    summary="Razorpay webhook receiver — NO JWT auth",
    include_in_schema=True,
)
async def razorpay_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: DB,
) -> dict:
    """
    Receives all Razorpay webhook events.

    CRITICAL ORDERING:
      1. raw_body = await request.body()  ← MUST be first
      2. Parse JSON from raw_body
      3. Verify HMAC signature against raw_body
      4. Store event (duplicate check)
      5. Return 200 immediately
      6. Process async in BackgroundTask
    """
    # Step 1: Read raw body BEFORE any parsing (Rule 8)
    raw_body = await request.body()

    # Step 2: Parse JSON
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        logger.critical("Razorpay webhook: invalid JSON body received")
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")

    # Step 3: Get signature header
    signature_header = request.headers.get("X-Razorpay-Signature", "")
    if not signature_header:
        logger.critical(
            "Razorpay webhook: missing X-Razorpay-Signature header"
        )
        raise HTTPException(status_code=400, detail="Missing X-Razorpay-Signature.")

    # Step 4: Verify HMAC-SHA256 signature
    # We need the webhook secret — try to get it from the account_id in payload
    account_id = payload.get("account_id", "")
    event_id = payload.get("id", "")
    event_type = payload.get("event", "")

    if not event_id or not event_type:
        logger.critical(
            "Razorpay webhook: missing event id or event type in payload"
        )
        raise HTTPException(status_code=400, detail="Invalid webhook payload structure.")

    # Resolve school_id from account_id (each school has their own Razorpay account)
    school_id = await _resolve_school_from_account(db, account_id)

    if school_id is None:
        # Unknown account_id — could be a test webhook or misconfiguration
        logger.warning(
            "Razorpay webhook: unknown account_id='%s' event_id='%s' — ignoring",
            account_id,
            event_id,
        )
        # Return 200 so Razorpay doesn't retry endlessly
        return {"status": "ignored", "reason": "unknown_account"}

    # Get webhook secret and verify
    webhook_secret = await _get_webhook_secret_for_school(db, school_id)
    is_valid = RazorpayService.verify_webhook_signature(
        raw_body=raw_body,
        signature_header=signature_header,
        webhook_secret=webhook_secret,
    )

    if not is_valid:
        logger.critical(
            "Razorpay webhook SIGNATURE INVALID event_id='%s' account='%s' school=%d",
            event_id,
            account_id,
            school_id,
        )
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    # Step 5: Store event and check for duplicates
    webhook_svc = RazorpayWebhookService(db)
    is_duplicate, db_event_id = await webhook_svc.store_webhook_event(
        event_id=event_id,
        event_type=event_type,
        payload=payload,
        raw_body=raw_body,
    )

    if is_duplicate:
        logger.info(
            "Razorpay webhook duplicate event_id='%s' — returning 200",
            event_id,
        )
        return {"status": "ok", "duplicate": True}

    # Step 6: Return 200 IMMEDIATELY (before processing)
    # Step 7: Process ASYNC in background
    background_tasks.add_task(
        webhook_svc.process_event_async,
        db_event_id=db_event_id,
        event_type=event_type,
        payload=payload,
    )

    logger.info(
        "Razorpay webhook received event_id='%s' type='%s' school=%d — processing async",
        event_id,
        event_type,
        school_id,
    )
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

async def _resolve_school_from_account(
    db: AsyncSession,
    account_id: str,
) -> int | None:
    """
    Find the school_id that has this Razorpay account_id configured.
    Razorpay's account_id is stored in schools.razorpay_account_id.
    Returns None if no school matches.
    """
    from sqlalchemy import text as sa_text

    if not account_id:
        return None

    stmt = sa_text(
        "SELECT school_id FROM schools WHERE razorpay_account_id = :account_id LIMIT 1"
    )
    result = await db.execute(stmt, {"account_id": account_id})
    row = result.scalar_one_or_none()
    return row


async def _get_webhook_secret_for_school(
    db: AsyncSession,
    school_id: int,
) -> str:
    """
    Fetch and decrypt the Razorpay webhook secret for a school.
    """
    from sqlalchemy import text as sa_text
    from app.infrastructure.encryption import EncryptionService

    stmt = sa_text(
        "SELECT razorpay_webhook_secret_encrypted FROM schools WHERE school_id = :sid"
    )
    result = await db.execute(stmt, {"sid": school_id})
    row = result.one_or_none()

    if row is None or not row.razorpay_webhook_secret_encrypted:
        raise HTTPException(
            status_code=500,
            detail=f"Webhook secret not configured for school_id={school_id}.",
        )

    enc = EncryptionService()
    return enc.decrypt_payment_key(row.razorpay_webhook_secret_encrypted)