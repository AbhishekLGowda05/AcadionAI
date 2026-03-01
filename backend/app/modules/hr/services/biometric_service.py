"""
Biometric Service — Business Logic for Device Management & Log Ingestion

Handles:
- Biometric device CRUD (admin-only)
- Biometric log ingestion from devices
- Device last-sync timestamp updates

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from app.core.exceptions import (
    InsufficientPermissionsError,
    ResourceNotFoundError,
)
from app.modules.hr.repositories import BiometricRepository
from app.modules.hr.schemas import (
    BiometricDeviceCreate,
    BiometricDeviceResponse,
    BiometricDeviceUpdate,
    BiometricLogIngestRequest,
    BiometricProcessResult,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class BiometricService:
    """
    Service layer for BiometricDevice and BiometricLog entities.

    Responsibilities:
    - Device CRUD with admin enforcement
    - Bulk log ingestion with device sync tracking
    - Converts ORM instances to Pydantic response schemas
    - Owns transaction boundaries (commit / rollback)
    """

    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = BiometricRepository(session)

    # ==================================================================
    # Device Management
    # ==================================================================

    async def list_devices(
        self,
        current_user: dict[str, Any],
    ) -> list[BiometricDeviceResponse]:
        """Admin only. List all biometric devices for the school."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        devices = await self.repo.list_devices(school_id)
        return [BiometricDeviceResponse.model_validate(d) for d in devices]

    async def create_device(
        self,
        data: BiometricDeviceCreate,
        current_user: dict[str, Any],
    ) -> BiometricDeviceResponse:
        """Admin only. Register a new biometric device."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        device = await self.repo.create_device(
            school_id=school_id,
            **data.model_dump(exclude_unset=True),
        )
        await self.session.commit()

        logger.info(
            "HR::BiometricService::create_device school_id=%d user_id=%s device_id=%d",
            school_id, str(current_user["user_id"]), device.id,
        )
        return BiometricDeviceResponse.model_validate(device)

    async def update_device(
        self,
        device_id: int,
        data: BiometricDeviceUpdate,
        current_user: dict[str, Any],
    ) -> BiometricDeviceResponse:
        """Admin only. Update a biometric device."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        device = await self.repo.update_device(school_id, device_id, updates)
        if device is None:
            raise ResourceNotFoundError(
                resource_type="BiometricDevice",
                resource_id=str(device_id),
            )

        await self.session.commit()

        logger.info(
            "HR::BiometricService::update_device school_id=%d user_id=%s device_id=%d",
            school_id, str(current_user["user_id"]), device_id,
        )
        return BiometricDeviceResponse.model_validate(device)

    # ==================================================================
    # Log Ingestion
    # ==================================================================

    async def ingest_logs(
        self,
        data: BiometricLogIngestRequest,
        current_user: dict[str, Any],
    ) -> BiometricProcessResult:
        """Ingest biometric punch logs from a device.

        Called by device push. Admin or device service account only.
        Bulk-inserts logs and updates the device last_sync timestamp.
        """
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        # Verify device exists
        device = await self.repo.get_device(school_id, data.device_id)
        if device is None:
            raise ResourceNotFoundError(
                resource_type="BiometricDevice",
                resource_id=str(data.device_id),
            )

        log_dicts = [entry.model_dump() for entry in data.logs]
        count = await self.repo.bulk_insert_logs(
            school_id, data.device_id, log_dicts,
        )
        await self.repo.update_last_sync(school_id, data.device_id)
        await self.session.commit()

        logger.info(
            "HR::BiometricService::ingest_logs school_id=%d user_id=%s device_id=%d logs=%d",
            school_id, str(current_user["user_id"]), data.device_id, count,
        )
        return BiometricProcessResult(
            device_id=data.device_id,
            logs_processed=count,
            attendance_records_created=0,
            attendance_records_updated=0,
            errors=[],
        )
