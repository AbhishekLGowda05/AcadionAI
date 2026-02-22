"""
API Key Service — Encrypted Key Vault Management

Manages encrypted API keys for external services (OpenRouter, Razorpay,
SMS gateways, etc.).

Business rules
--------------
- Raw API keys and secrets are accepted in plaintext and **encrypted**
  by the service layer before persistence.  They are **never** returned
  in any response.
- Key rotation preserves the current key as ``previous_key`` for
  graceful rollover.
- ``ServiceAPIKeyResponse`` exposes **metadata only** plus derived
  booleans ``has_secret`` and ``has_webhook_secret``.
- Keys can be **school-scoped** or **platform-wide** (``school_id``
  is ``None``).
- Deactivation is a soft operation — the row remains for audit.

Transaction ownership
---------------------
This service **commits** on success and **rolls back** on failure.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    DuplicateResourceError,
    EncryptionError,
    ResourceNotFoundError,
)
from app.infrastructure import encryption_service
from app.modules.core.repositories import (
    AuditRepository,
    ServiceAPIKeyRepository,
)
from app.modules.core.schemas import (
    ServiceAPIKeyCreate,
    ServiceAPIKeyResponse,
    ServiceAPIKeyRotate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class APIKeyService:
    """Manages encrypted API keys for external services."""

    __slots__ = ("session", "key_repo", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.key_repo = ServiceAPIKeyRepository(session)
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # Key Queries
    # ==================================================================

    async def list_keys(
        self,
        current_user: dict[str, Any],
        key_type: str | None = None,
        is_active: bool | None = None,
    ) -> list[ServiceAPIKeyResponse]:
        """List API keys for the caller's school."""
        school_id: int = current_user["school_id"]
        keys = await self.key_repo.list_keys(
            school_id=school_id,
            key_type=key_type,
            is_active=is_active,
        )
        return [self._to_response(k) for k in keys]

    async def get_key(
        self,
        key_id: int,
        current_user: dict[str, Any],
    ) -> ServiceAPIKeyResponse:
        """Get a single API key by ID (metadata only)."""
        key = await self._get_and_verify(key_id, current_user)
        return self._to_response(key)

    # ==================================================================
    # Key Creation
    # ==================================================================

    async def create_key(
        self,
        payload: ServiceAPIKeyCreate,
        current_user: dict[str, Any],
    ) -> ServiceAPIKeyResponse:
        """
        Register a new API key.

        Encrypts the raw key, secret, and webhook secret before storage.
        """
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        try:
            # Encrypt sensitive fields
            encrypted_key = encryption_service.encrypt(payload.api_key)
            encrypted_secret = (
                encryption_service.encrypt(payload.api_secret)
                if payload.api_secret
                else None
            )
            encrypted_webhook = (
                encryption_service.encrypt(payload.webhook_secret)
                if payload.webhook_secret
                else None
            )

            key_data: dict[str, Any] = {
                "school_id": school_id,
                "key_name": payload.key_name,
                "key_type": payload.key_type,
                "api_key_encrypted": encrypted_key,
                "active_key": encrypted_key,
                "api_secret_encrypted": encrypted_secret,
                "webhook_secret_encrypted": encrypted_webhook,
                "is_active": True,
                "rotation_schedule_days": payload.rotation_schedule_days,
                "created_by": user_id,
            }

            key = await self.key_repo.create_key(key_data)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "CREATE",
                "table_name": "service_api_keys",
                "record_id": str(key.id),
                "new_data": {
                    "key_name": payload.key_name,
                    "key_type": payload.key_type,
                    "has_secret": payload.api_secret is not None,
                    "has_webhook_secret": payload.webhook_secret is not None,
                },
            })

            await self.session.commit()
            logger.info(
                "API key %s (%s) created for school %d by %s",
                payload.key_name, payload.key_type, school_id, user_id,
            )
            return self._to_response(key)
        except DuplicateResourceError:
            raise
        except EncryptionError:
            await self.session.rollback()
            logger.exception("Encryption failed creating API key")
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to create API key for school %d", school_id,
            )
            raise

    # ==================================================================
    # Key Rotation
    # ==================================================================

    async def rotate_key(
        self,
        key_id: int,
        payload: ServiceAPIKeyRotate,
        current_user: dict[str, Any],
    ) -> ServiceAPIKeyResponse:
        """
        Rotate an existing API key.

        The current ``active_key`` is preserved as ``previous_key``.
        """
        existing = await self._get_and_verify(key_id, current_user)
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        if not existing.is_active:
            raise ResourceNotFoundError(
                resource_type="ServiceAPIKey",
                resource_id=str(key_id),
            )

        try:
            new_encrypted_key = encryption_service.encrypt(payload.new_api_key)
            new_encrypted_secret = (
                encryption_service.encrypt(payload.new_api_secret)
                if payload.new_api_secret
                else None
            )

            rotated = await self.key_repo.rotate_key(
                key_id,
                new_encrypted_key=new_encrypted_key,
                new_encrypted_secret=new_encrypted_secret,
            )
            if rotated is None:
                raise ResourceNotFoundError(
                    resource_type="ServiceAPIKey",
                    resource_id=str(key_id),
                )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "ROTATE_KEY",
                "table_name": "service_api_keys",
                "record_id": str(key_id),
                "new_data": {
                    "key_name": rotated.key_name,
                    "key_type": rotated.key_type,
                    "has_new_secret": payload.new_api_secret is not None,
                },
            })

            await self.session.commit()
            logger.info(
                "API key %d rotated for school %d by %s",
                key_id, school_id, user_id,
            )
            return self._to_response(rotated)
        except (ResourceNotFoundError, EncryptionError):
            raise
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to rotate API key %d", key_id)
            raise

    # ==================================================================
    # Key Deactivation
    # ==================================================================

    async def deactivate_key(
        self,
        key_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """Deactivate an API key (soft delete)."""
        existing = await self._get_and_verify(key_id, current_user)
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        try:
            await self.key_repo.deactivate_key(key_id)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "DEACTIVATE_KEY",
                "table_name": "service_api_keys",
                "record_id": str(key_id),
                "old_data": {
                    "key_name": existing.key_name,
                    "key_type": existing.key_type,
                    "is_active": True,
                },
                "new_data": {"is_active": False},
            })

            await self.session.commit()
            logger.info(
                "API key %d deactivated for school %d by %s",
                key_id, school_id, user_id,
            )
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to deactivate API key %d", key_id)
            raise

    # ==================================================================
    # Internal: Decrypt key for service-to-service use
    # ==================================================================

    async def get_decrypted_key(
        self,
        school_id: int | None,
        key_type: str,
    ) -> dict[str, str | None]:
        """
        Retrieve and decrypt an active API key for internal use.

        Returns a dict with ``api_key`` and optionally ``api_secret``
        and ``webhook_secret``.  Never exposed through the API layer.
        """
        key = await self.key_repo.get_active_key(school_id, key_type)
        if key is None:
            raise ResourceNotFoundError(
                resource_type="ServiceAPIKey",
                resource_id=f"{key_type}:{school_id}",
            )

        try:
            result: dict[str, str | None] = {
                "api_key": encryption_service.decrypt(key.api_key_encrypted),
            }
            if key.api_secret_encrypted:
                result["api_secret"] = encryption_service.decrypt(
                    key.api_secret_encrypted,
                )
            else:
                result["api_secret"] = None

            if key.webhook_secret_encrypted:
                result["webhook_secret"] = encryption_service.decrypt(
                    key.webhook_secret_encrypted,
                )
            else:
                result["webhook_secret"] = None

            return result
        except Exception as exc:
            logger.exception("Failed to decrypt API key %d", key.id)
            raise EncryptionError(
                message="Failed to decrypt API key",
                details={"key_id": key.id, "key_type": key_type},
            ) from exc

    # ==================================================================
    # Private helpers
    # ==================================================================

    async def _get_and_verify(
        self,
        key_id: int,
        current_user: dict[str, Any],
    ) -> Any:
        """Fetch a key and verify it belongs to the caller's school."""
        key = await self.key_repo.get_key(key_id)
        if key is None:
            raise ResourceNotFoundError(
                resource_type="ServiceAPIKey",
                resource_id=str(key_id),
            )
        # School-scoped keys must match
        if key.school_id is not None and key.school_id != current_user["school_id"]:
            raise ResourceNotFoundError(
                resource_type="ServiceAPIKey",
                resource_id=str(key_id),
            )
        return key

    @staticmethod
    def _to_response(key: Any) -> ServiceAPIKeyResponse:
        """Convert an ORM key to a response schema with derived fields."""
        data = {
            "id": key.id,
            "school_id": key.school_id,
            "key_name": key.key_name,
            "key_type": key.key_type,
            "is_active": key.is_active,
            "last_rotated_at": key.last_rotated_at,
            "rotation_schedule_days": key.rotation_schedule_days,
            "created_at": key.created_at,
            "updated_at": key.updated_at,
            "created_by": key.created_by,
            "has_secret": key.api_secret_encrypted is not None,
            "has_webhook_secret": key.webhook_secret_encrypted is not None,
        }
        return ServiceAPIKeyResponse.model_validate(data)
