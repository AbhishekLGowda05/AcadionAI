"""
School Service — Business Logic for School & Academic Year Management

Handles:
- School CRUD with audit logging
- Payment configuration with encryption at rest
- School configuration summary with Redis caching
- Academic year lifecycle (create, activate, update)

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    AuthorizationError,
    DuplicateResourceError,
    EncryptionError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.core.repositories import AuditRepository, SchoolRepository
from app.modules.core.schemas import (
    AcademicYearCreate,
    AcademicYearResponse,
    AcademicYearUpdate,
    SchoolCreate,
    SchoolResponse,
    SchoolUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.infrastructure.encryption import EncryptionService
    from app.infrastructure.redis_client import RedisClient

logger = logging.getLogger(__name__)


class SchoolService:
    """
    Service layer for :class:`School` and :class:`AcademicYear` entities.

    Responsibilities:
    - Enforces business rules (single active academic year, no overlapping dates)
    - Encrypts payment gateway credentials before storage
    - Writes audit logs for sensitive mutations
    - Manages Redis cache for school configuration
    - Converts ORM instances to Pydantic response schemas
    """

    def __init__(
        self,
        session: AsyncSession,
        redis: RedisClient,
        encryption: EncryptionService,
    ) -> None:
        self.session = session
        self.redis = redis
        self.encryption = encryption
        self.school_repo = SchoolRepository(session)
        self.audit_repo = AuditRepository(session)

    # ------------------------------------------------------------------
    # School — Read
    # ------------------------------------------------------------------

    async def get_school(
        self,
        school_id: int,
        current_user: dict[str, Any],
    ) -> SchoolResponse:
        """
        Get a school by ID with ownership validation.

        - **admin** (``school_id`` is set): may only access their own school.
        - **super_admin** (``school_id`` is ``None``): may access any school.

        Args:
            school_id: School identifier.
            current_user: Authenticated user context from JWT.

        Returns:
            School response schema.

        Raises:
            AuthorizationError: If the caller is not allowed to view the school.
            ResourceNotFoundError: If the school does not exist.
        """
        school = await self.school_repo.get(school_id)
        if school is None:
            raise ResourceNotFoundError(
                resource_type="School",
                resource_id=str(school_id),
            )

        role = current_user.get("role")
        caller_school_id = current_user.get("school_id")

        if role == "super_admin":
            # Super-admin may access any school
            pass
        else:
            # Admin — must match their JWT school_id
            if school.school_id != caller_school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

        return SchoolResponse.model_validate(school)

    async def get_school_with_active_year(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Get the current user's school with its active academic year.

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            Dict containing ``school`` and ``active_academic_year``.

        Raises:
            ResourceNotFoundError: If the school does not exist.
        """
        school_id: int = current_user["school_id"]
        school = await self.school_repo.get_with_years(school_id)
        if school is None:
            raise ResourceNotFoundError(
                resource_type="School",
                resource_id=str(school_id),
            )

        active_year = None
        for year in school.academic_years:
            if year.is_active:
                active_year = AcademicYearResponse.model_validate(year)
                break

        return {
            "school": SchoolResponse.model_validate(school),
            "active_academic_year": active_year,
        }

    async def get_school_config_summary(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Get a cached school configuration summary for the dashboard.

        Checks Redis first (key ``school:{id}:config``, TTL 10 min).
        Falls back to the database on cache miss.

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            Configuration summary dict.

        Raises:
            ResourceNotFoundError: If the school does not exist.
        """
        school_id: int = current_user["school_id"]
        cache_key = f"school:{school_id}:config"

        # Try cache first
        cached = await self.redis.get_json(cache_key)
        if cached is not None:
            return cached

        # Cache miss — build from database
        school = await self.school_repo.get_with_years(school_id)
        if school is None:
            raise ResourceNotFoundError(
                resource_type="School",
                resource_id=str(school_id),
            )

        active_year = None
        for year in school.academic_years:
            if year.is_active:
                active_year = {
                    "id": year.id,
                    "name": year.name,
                    "start_date": year.start_date.isoformat(),
                    "end_date": year.end_date.isoformat(),
                }
                break

        summary: dict[str, Any] = {
            "school_id": school.school_id,
            "name": school.name,
            "is_active": school.is_active,
            "has_payment_configured": (
                school.razorpay_key_id_encrypted is not None
            ),
            "active_academic_year": active_year,
            "total_academic_years": len(school.academic_years),
        }

        # Store in cache — 10 minutes
        await self.redis.set_json(cache_key, summary, ttl=600)
        return summary

    async def list_owned_schools(
        self,
        current_user: dict[str, Any],
    ) -> list[SchoolResponse]:
        """
        List all schools created by the caller (super-admin only).

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            List of school response schemas.
        """
        owner_id = UUID(current_user["user_id"])
        schools = await self.school_repo.list_owned_by(owner_id)
        return [SchoolResponse.model_validate(s) for s in schools]

    # ------------------------------------------------------------------
    # School — Write
    # ------------------------------------------------------------------

    async def create_school(
        self,
        data: SchoolCreate,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> SchoolResponse:
        """
        Create a new school (super-admin action).

        Args:
            data: School creation payload.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Newly created school response.

        Raises:
            DuplicateResourceError: If the school name already exists.
        """
        try:
            school_data = data.model_dump(exclude_none=True)
            school = await self.school_repo.create_school(school_data)

            # Audit log
            await self.audit_repo.log_action({
                "school_id": school.school_id,
                "user_id": current_user["user_id"],
                "action": "CREATE",
                "table_name": "schools",
                "record_id": str(school.school_id),
                "old_data": None,
                "new_data": {
                    "name": school.name,
                    "city": school.city,
                    "state": school.state,
                },
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()
            return SchoolResponse.model_validate(school)
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def update_school(
        self,
        data: SchoolUpdate,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> SchoolResponse:
        """
        Update the current user's school profile.

        Args:
            data: Partial update payload.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated school response.

        Raises:
            ResourceNotFoundError: If the school does not exist.
        """
        school_id: int = current_user["school_id"]

        try:
            # Fetch old state for audit
            old_school = await self.school_repo.get(school_id)
            if old_school is None:
                raise ResourceNotFoundError(
                    resource_type="School",
                    resource_id=str(school_id),
                )

            old_data = {
                "name": old_school.name,
                "address": old_school.address,
                "city": old_school.city,
                "state": old_school.state,
                "phone_number": old_school.phone_number,
                "email": old_school.email,
                "website": old_school.website,
                "logo_url": old_school.logo_url,
                "is_active": old_school.is_active,
            }

            updates = data.model_dump(exclude_none=True)
            if not updates:
                return SchoolResponse.model_validate(old_school)

            updated_school = await self.school_repo.update_school(
                school_id, updates,
            )
            if updated_school is None:
                raise ResourceNotFoundError(
                    resource_type="School",
                    resource_id=str(school_id),
                )

            new_data = {
                "name": updated_school.name,
                "address": updated_school.address,
                "city": updated_school.city,
                "state": updated_school.state,
                "phone_number": updated_school.phone_number,
                "email": updated_school.email,
                "website": updated_school.website,
                "logo_url": updated_school.logo_url,
                "is_active": updated_school.is_active,
            }

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "UPDATE",
                "table_name": "schools",
                "record_id": str(school_id),
                "old_data": old_data,
                "new_data": new_data,
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            # Invalidate config cache
            await self.redis.delete(f"school:{school_id}:config")

            await self.session.commit()
            return SchoolResponse.model_validate(updated_school)
        except (ResourceNotFoundError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def update_payment_config(
        self,
        razorpay_key_id: str | None = None,
        razorpay_key_secret: str | None = None,
        razorpay_webhook_secret: str | None = None,
        *,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> SchoolResponse:
        """
        Update payment gateway credentials (Razorpay).

        Encrypts raw keys before storage.  Never stores plaintext.

        Args:
            razorpay_key_id: Raw Razorpay key ID.
            razorpay_key_secret: Raw Razorpay key secret.
            razorpay_webhook_secret: Raw Razorpay webhook secret.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated school response (without encrypted fields).

        Raises:
            ResourceNotFoundError: If the school does not exist.
            EncryptionError: If encryption fails.
        """
        school_id: int = current_user["school_id"]

        try:
            old_school = await self.school_repo.get(school_id)
            if old_school is None:
                raise ResourceNotFoundError(
                    resource_type="School",
                    resource_id=str(school_id),
                )

            updates: dict[str, Any] = {}
            audit_changes: dict[str, str] = {}

            if razorpay_key_id is not None:
                encrypted = self.encryption.encrypt_payment_key(razorpay_key_id)
                updates["razorpay_key_id_encrypted"] = encrypted.encode("utf-8")
                audit_changes["razorpay_key_id"] = f"updated (length={len(razorpay_key_id)})"

            if razorpay_key_secret is not None:
                encrypted = self.encryption.encrypt_payment_key(razorpay_key_secret)
                updates["razorpay_key_secret_encrypted"] = encrypted.encode("utf-8")
                audit_changes["razorpay_key_secret"] = f"updated (length={len(razorpay_key_secret)})"

            if razorpay_webhook_secret is not None:
                encrypted = self.encryption.encrypt_payment_key(razorpay_webhook_secret)
                updates["razorpay_webhook_secret_encrypted"] = encrypted.encode("utf-8")
                audit_changes["razorpay_webhook_secret"] = f"updated (length={len(razorpay_webhook_secret)})"

            if not updates:
                return SchoolResponse.model_validate(old_school)

            updated_school = await self.school_repo.update_school(
                school_id, updates,
            )

            old_data = {
                "has_razorpay_key_id": old_school.razorpay_key_id_encrypted is not None,
                "has_razorpay_key_secret": old_school.razorpay_key_secret_encrypted is not None,
                "has_razorpay_webhook_secret": old_school.razorpay_webhook_secret_encrypted is not None,
            }

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "UPDATE_PAYMENT_CONFIG",
                "table_name": "schools",
                "record_id": str(school_id),
                "old_data": old_data,
                "new_data": audit_changes,
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()

            return SchoolResponse.model_validate(updated_school)
        except (ResourceNotFoundError, EncryptionError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------
    # Suspend / Activate
    # ------------------------------------------------------------------

    async def suspend_school(
        self,
        school_id: int,
        reason: str,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> SchoolResponse:
        """
        Suspend a school. **Super-admin only.**

        Args:
            school_id: School to suspend.
            reason: Human-readable suspension reason.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated school response.

        Raises:
            ResourceNotFoundError: If the school does not exist.
        """
        try:
            school = await self.school_repo.get(school_id)
            if school is None:
                raise ResourceNotFoundError(
                    resource_type="School",
                    resource_id=str(school_id),
                )

            await self.school_repo.suspend_school(school_id, reason)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "SUSPEND",
                "table_name": "schools",
                "record_id": str(school_id),
                "old_data": {
                    "is_active": school.is_active,
                },
                "new_data": {
                    "is_active": False,
                    "configuration.suspended": True,
                    "configuration.suspended_reason": reason,
                },
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()

            updated = await self.school_repo.get(school_id)
            return SchoolResponse.model_validate(updated)
        except ResourceNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def activate_school(
        self,
        school_id: int,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> SchoolResponse:
        """
        Re-activate a suspended school. **Super-admin only.**

        Args:
            school_id: School to activate.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated school response.

        Raises:
            ResourceNotFoundError: If the school does not exist.
        """
        try:
            school = await self.school_repo.get(school_id)
            if school is None:
                raise ResourceNotFoundError(
                    resource_type="School",
                    resource_id=str(school_id),
                )

            await self.school_repo.activate_school(school_id)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "ACTIVATE",
                "table_name": "schools",
                "record_id": str(school_id),
                "old_data": {
                    "is_active": school.is_active,
                },
                "new_data": {
                    "is_active": True,
                },
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()

            updated = await self.school_repo.get(school_id)
            return SchoolResponse.model_validate(updated)
        except ResourceNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------
    # Academic Year
    # ------------------------------------------------------------------

    async def list_academic_years(
        self,
        current_user: dict[str, Any],
    ) -> list[AcademicYearResponse]:
        """
        List all academic years for the current user's school.

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            List of academic year response schemas, newest first.
        """
        school_id: int = current_user["school_id"]
        years = await self.school_repo.list_academic_years(school_id)
        return [AcademicYearResponse.model_validate(y) for y in years]

    async def create_academic_year(
        self,
        data: AcademicYearCreate,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> AcademicYearResponse:
        """
        Create a new academic year for the current user's school.

        Validates that no existing academic year has overlapping dates.
        If ``is_active`` is True, deactivates all other years.

        Args:
            data: Academic year creation payload.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Newly created academic year response.

        Raises:
            InvalidDataError: If date range overlaps an existing year.
            DuplicateResourceError: If name is not unique for the school.
        """
        school_id: int = current_user["school_id"]

        try:
            # Check for overlapping date ranges
            existing_years = await self.school_repo.list_academic_years(school_id)
            for existing in existing_years:
                if (
                    data.start_date <= existing.end_date
                    and data.end_date >= existing.start_date
                ):
                    raise InvalidDataError(
                        message=(
                            f"Date range overlaps with existing academic year "
                            f"'{existing.name}' ({existing.start_date} to {existing.end_date})"
                        ),
                        field_errors={
                            "start_date": "Overlapping date range",
                            "end_date": "Overlapping date range",
                        },
                    )

            year_data = data.model_dump(exclude={"is_active"})
            academic_year = await self.school_repo.create_academic_year(
                school_id, year_data,
            )

            # If requested as active, deactivate others and activate this one
            if data.is_active:
                await self.school_repo.set_active_academic_year(
                    school_id, academic_year.id,
                )
                # Refresh to get updated is_active
                await self.session.refresh(academic_year)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "CREATE",
                "table_name": "academic_years",
                "record_id": str(academic_year.id),
                "old_data": None,
                "new_data": {
                    "name": academic_year.name,
                    "start_date": academic_year.start_date.isoformat(),
                    "end_date": academic_year.end_date.isoformat(),
                    "is_active": academic_year.is_active,
                },
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()

            return AcademicYearResponse.model_validate(academic_year)
        except (InvalidDataError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def set_active_academic_year(
        self,
        year_id: int,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> AcademicYearResponse:
        """
        Set a specific academic year as active, deactivating all others.

        Args:
            year_id: Academic year to activate.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            The activated academic year response.

        Raises:
            ResourceNotFoundError: If the academic year does not exist.
            AuthorizationError: If the year belongs to a different school.
        """
        school_id: int = current_user["school_id"]

        try:
            # Verify the year exists and belongs to this school
            years = await self.school_repo.list_academic_years(school_id)
            target_year = None
            previous_active = None
            for year in years:
                if year.id == year_id:
                    target_year = year
                if year.is_active:
                    previous_active = year

            if target_year is None:
                raise ResourceNotFoundError(
                    resource_type="AcademicYear",
                    resource_id=str(year_id),
                )

            if target_year.school_id != school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

            await self.school_repo.set_active_academic_year(school_id, year_id)

            old_data = None
            if previous_active:
                old_data = {
                    "previous_active_year_id": previous_active.id,
                    "previous_active_year_name": previous_active.name,
                }

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "SET_ACTIVE_ACADEMIC_YEAR",
                "table_name": "academic_years",
                "record_id": str(year_id),
                "old_data": old_data,
                "new_data": {
                    "active_year_id": year_id,
                    "active_year_name": target_year.name,
                },
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()

            # Refresh to get the updated state
            await self.session.refresh(target_year)
            return AcademicYearResponse.model_validate(target_year)
        except (ResourceNotFoundError, AuthorizationError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------
    # Dashboard, Onboarding, Logo, Payment Status, Activity Feed
    # ------------------------------------------------------------------

    async def get_full_dashboard(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Composite dashboard payload: config summary + KPI counters.

        Merges :meth:`get_school_config_summary` with
        :meth:`SchoolRepository.get_dashboard_kpis`.
        """
        school_id: int = current_user["school_id"]
        config = await self.get_school_config_summary(current_user)
        kpis = await self.school_repo.get_dashboard_kpis(school_id)
        return {**config, **kpis}

    async def get_onboarding_status(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, bool]:
        """
        Return onboarding checklist for the current user's school.

        Delegates to :meth:`SchoolRepository.get_onboarding_status`.
        """
        school_id: int = current_user["school_id"]
        return await self.school_repo.get_onboarding_status(school_id)

    async def upload_school_logo(
        self,
        logo_url: str,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> SchoolResponse:
        """
        Persist a logo URL that was uploaded by the caller.

        Args:
            logo_url: Public URL of the uploaded logo.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated school response.
        """
        school_id: int = current_user["school_id"]
        try:
            school = await self.school_repo.upload_logo(school_id, logo_url)
            if school is None:
                raise ResourceNotFoundError(
                    resource_type="School",
                    resource_id=str(school_id),
                )

            await self.audit_repo.log_action({
                "user_id": current_user["user_id"],
                "action": "UPLOAD_LOGO",
                "table_name": "schools",
                "record_id": str(school_id),
                "new_data": {"logo_url": logo_url},
                "ip_address": ip_address,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()
            return SchoolResponse.model_validate(school)
        except ResourceNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def get_payment_config_status(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, bool]:
        """
        Return which Razorpay credential fields have been configured.

        Returns:
            Dict with ``has_key_id``, ``has_key_secret``,
            ``has_webhook_secret`` boolean flags.
        """
        school_id: int = current_user["school_id"]
        school = await self.school_repo.get(school_id)
        if school is None:
            raise ResourceNotFoundError(
                resource_type="School",
                resource_id=str(school_id),
            )
        return {
            "has_key_id": school.razorpay_key_id_encrypted is not None,
            "has_key_secret": school.razorpay_key_secret_encrypted is not None,
            "has_webhook_secret": school.razorpay_webhook_secret_encrypted is not None,
        }

    async def get_activity_feed(
        self,
        current_user: dict[str, Any],
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """
        Return recent audit activity for the current user's school.

        Args:
            current_user: Authenticated user context from JWT.
            limit: Maximum entries.

        Returns:
            List of lightweight dicts with ``action_type``, ``table_name``,
            ``record_id``, ``user_id``, ``action_timestamp``.
        """
        school_id: int = current_user["school_id"]
        entries = await self.school_repo.get_activity_feed(school_id, limit)
        return [
            {
                "action_type": e.action_type,
                "table_name": e.table_name,
                "record_id": e.record_id,
                "user_id": str(e.user_id),
                "action_timestamp": (
                    e.action_timestamp.isoformat() if e.action_timestamp else None
                ),
            }
            for e in entries
        ]

    async def update_academic_year(
        self,
        year_id: int,
        data: AcademicYearUpdate,
        current_user: dict[str, Any],
        ip_address: str | None = None,
        request_id: UUID | None = None,
    ) -> AcademicYearResponse:
        """
        Update metadata for an existing academic year.

        If ``is_active`` is set to True, all other years are deactivated.

        Args:
            year_id: Academic year to update.
            data: Partial update payload.
            current_user: Authenticated user context from JWT.
            ip_address: Caller IP for audit logging.
            request_id: Request correlation ID.

        Returns:
            Updated academic year response.

        Raises:
            ResourceNotFoundError: If the academic year does not exist.
            AuthorizationError: If the year belongs to a different school.
        """
        school_id: int = current_user["school_id"]

        try:
            # Find the target year
            years = await self.school_repo.list_academic_years(school_id)
            target_year = None
            for year in years:
                if year.id == year_id:
                    target_year = year
                    break

            if target_year is None:
                raise ResourceNotFoundError(
                    resource_type="AcademicYear",
                    resource_id=str(year_id),
                )

            if target_year.school_id != school_id:
                raise AuthorizationError(
                    message="You do not have permission to access this resource",
                )

            old_data = {
                "name": target_year.name,
                "start_date": target_year.start_date.isoformat(),
                "end_date": target_year.end_date.isoformat(),
                "is_active": target_year.is_active,
            }

            updates = data.model_dump(exclude_none=True)
            if not updates:
                return AcademicYearResponse.model_validate(target_year)

            # Handle activation separately
            should_activate = updates.pop("is_active", None)

            # Apply non-activation updates
            if updates:
                for key, value in updates.items():
                    setattr(target_year, key, value)
                await self.session.flush()

            # Activate if requested
            if should_activate is True:
                await self.school_repo.set_active_academic_year(
                    school_id, year_id,
                )

            await self.session.refresh(target_year)

            new_data = {
                "name": target_year.name,
                "start_date": target_year.start_date.isoformat(),
                "end_date": target_year.end_date.isoformat(),
                "is_active": target_year.is_active,
            }

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": current_user["user_id"],
                "action": "UPDATE",
                "table_name": "academic_years",
                "record_id": str(year_id),
                "old_data": old_data,
                "new_data": new_data,
                "ip_address": ip_address,
                "request_id": request_id,
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.redis.delete(f"school:{school_id}:config")
            await self.session.commit()

            return AcademicYearResponse.model_validate(target_year)
        except (ResourceNotFoundError, AuthorizationError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise
