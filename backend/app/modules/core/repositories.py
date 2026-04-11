"""
Core module repositories.

Provides the data-access layer for platform-level entities:

- Schools and academic years
- User profiles and roles
- Module subscriptions
- AI quota tracking and usage logging
- API key vault management
- Audit logging and security
- Settings and configuration cache

All repositories follow the async repository pattern with
constructor-injected ``AsyncSession`` for testability and
transaction control at the service layer.

Design principles:

1. **Flush, never commit** — the service layer owns the transaction.
2. **Multi-tenant safety** — every school-scoped query filters by
   ``school_id`` extracted from the JWT.  Global tables (modules,
   roles, login_attempts, user_preferences) are exempt.
3. **Type-safe** — full ``Mapped[T]`` / return-type annotations.
4. **No business logic** — repositories are pure data access.
5. **BaseRepository** — common CRUD inherited; domain-specific methods added.
6. **Standardised errors** — ``IntegrityError`` is translated to
   ``DuplicateResourceError`` domain exceptions.
7. **Soft-delete awareness** — models with ``SoftDeleteMixin`` exclude
   deleted rows by default.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import delete, func, select, text, update, cast
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.dialects.postgresql import INET

from app.core.exceptions import DuplicateResourceError
from app.db.base_repository import BaseRepository
from app.modules.core.models import (
    AcademicYear,
    AIUsageRecord,
    AuditLog,
    LoginAttempt,
    Module,
    Profile,
    Role,
    School,
    SchoolAIQuota,
    SchoolConfigCache,
    SchoolModule,
    SchoolSetting,
    ServiceAPIKey,
    UserPreference,
    UserRole,
)

from uuid import UUID


# ======================================================================
# 1. SchoolRepository
# ======================================================================


class SchoolRepository(BaseRepository[School]):
    """
    Data-access layer for :class:`School` and :class:`AcademicYear` models.

    ``School`` is the multi-tenant root entity — it does **not** carry a
    ``school_id`` FK to itself, so ``school_id_field`` is ``None``.

    Manages:
    - School CRUD (inherited + domain-specific)
    - School suspension / activation
    - Academic-year configuration
    """

    model = School
    pk_field = "school_id"
    school_id_field = None          # School is not tenant-scoped on itself
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # School — domain-specific queries
    # ------------------------------------------------------------------

    async def get_with_years(
        self, school_id: int,
    ) -> School | None:
        """
        Get a school with all academic years eager-loaded.

        The caller (service layer) decides which year is "active" —
        that is business logic, not data access.

        Args:
            school_id: Unique school identifier.

        Returns:
            :class:`School` with ``academic_years`` pre-loaded, or ``None``.
        """
        stmt = (
            select(School)
            .where(School.school_id == school_id)
            .options(selectinload(School.academic_years))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_schools(
        self,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
    ) -> list[School]:
        """
        List schools with pagination and optional status filters.

        Args:
            limit: Maximum rows to return.
            offset: Number of rows to skip.
            is_active: Filter on ``is_active`` flag.

        Returns:
            List of :class:`School` instances.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.list(
            limit=limit, offset=offset, filters=filters,
        )

    async def create_school(self, school_data: dict[str, Any]) -> School:
        """
        Create a new school record.

        Args:
            school_data: Column values for the new school.

        Returns:
            The newly created :class:`School` (with DB-generated defaults).

        Raises:
            DuplicateResourceError: If a unique-constraint violation occurs.
        """
        return await self.create(
            school_data,
            resource_type="School",
            conflicting_field="name",
        )

    async def update_school(
        self, school_id: int, updates: dict[str, Any],
    ) -> School | None:
        """
        Update an existing school's details.

        Args:
            school_id: School to update.
            updates: Column → value mapping of fields to change.

        Returns:
            Updated :class:`School`, or ``None`` if the school was not found.
        """
        return await self.update(school_id, updates)

    async def delete_school(self, school_id: int) -> bool:
        """
        Hard-delete a school (use with extreme caution).

        In production, prefer ``suspend_school`` instead.

        Args:
            school_id: School to delete.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(school_id, hard=True)

    async def suspend_school(self, school_id: int, reason: str) -> None:
        """
        Suspend a school.

        Sets ``is_suspended = True`` and ``is_active = False`` on the ORM
        model.  Suspension audit keys are also written to ``configuration``
        JSONB for historical record.

        Args:
            school_id: School to suspend.
            reason: Human-readable suspension reason.
        """
        school = await self.get(school_id)
        if school is None:
            return
        configuration = dict(school.configuration or {})
        configuration["suspended"] = True
        configuration["suspended_reason"] = reason
        configuration["suspended_at"] = dt.datetime.utcnow().isoformat()
        school.configuration = configuration
        school.is_active = False
        school.is_suspended = True
        await self.session.flush()

    async def activate_school(self, school_id: int) -> None:
        """
        Reactivate a suspended school.

        Clears suspension keys from the ``configuration`` JSONB and
        sets ``is_active = True``.

        Args:
            school_id: School to reactivate.
        """
        school = await self.get(school_id)
        if school is None:
            return
        configuration = dict(school.configuration or {})
        configuration.pop("suspended", None)
        configuration.pop("suspended_reason", None)
        configuration.pop("suspended_at", None)
        school.configuration = configuration
        school.is_active = True
        school.is_suspended = False
        await self.session.flush()

    async def count_schools(
        self,
        is_active: bool | None = None,
    ) -> int:
        """
        Count schools matching the given filters.

        Args:
            is_active: Optional filter on ``is_active``.

        Returns:
            Number of matching schools.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(filters=filters)

    async def exists_school(self, school_id: int) -> bool:
        """
        Check whether a school exists.

        Args:
            school_id: Unique school identifier.

        Returns:
            ``True`` if the school exists.
        """
        return await self.exists(school_id)

    # ------------------------------------------------------------------
    # Academic Year
    # ------------------------------------------------------------------

    async def get_active_academic_year(
        self, school_id: int,
    ) -> AcademicYear | None:
        """
        Get the currently active academic year for a school.

        Args:
            school_id: Target school.

        Returns:
            Active :class:`AcademicYear`, or ``None`` if none is active.
        """
        stmt = select(AcademicYear).where(
            AcademicYear.school_id == school_id,
            AcademicYear.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_academic_years(self, school_id: int) -> list[AcademicYear]:
        """
        List all academic years for a school, newest first.

        Args:
            school_id: Target school.

        Returns:
            Ordered list of :class:`AcademicYear` instances.
        """
        stmt = (
            select(AcademicYear)
            .where(AcademicYear.school_id == school_id)
            .order_by(AcademicYear.start_date.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_academic_year(
        self, school_id: int, year_data: dict[str, Any],
    ) -> AcademicYear:
        """
        Create a new academic year for a school.

        Args:
            school_id: Owning school.
            year_data: Column values (``name``, ``start_date``, ``end_date``, etc.).

        Returns:
            The newly created :class:`AcademicYear`.
        """
        academic_year = AcademicYear(school_id=school_id, **year_data)
        self.session.add(academic_year)
        await self.session.flush()
        await self.session.refresh(academic_year)
        return academic_year

    async def set_active_academic_year(
        self, school_id: int, year_id: int,
    ) -> None:
        """
        Set one academic year as active and deactivate all others.

        Uses a two-step approach that avoids triggering the DB constraint
        which requires at least one active year per school:
        1. Activate the target year first.
        2. Deactivate every *other* year for the school.

        Args:
            school_id: Owning school.
            year_id: The year to activate.
        """
        # Step 1 — Activate the target year first (ensures there's always
        # at least one active year, satisfying the DB trigger).
        activate = (
            update(AcademicYear)
            .where(
                AcademicYear.school_id == school_id,
                AcademicYear.id == year_id,
            )
            .values(is_active=True)
        )
        await self.session.execute(activate)

        # Step 2 — Deactivate all other years for this school.
        deactivate = (
            update(AcademicYear)
            .where(
                AcademicYear.school_id == school_id,
                AcademicYear.id != year_id,
            )
            .values(is_active=False)
        )
        await self.session.execute(deactivate)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Ownership queries (super_admin)
    # ------------------------------------------------------------------

    async def list_owned_by(self, owner_id: UUID) -> list[School]:
        """Return all schools (super_admin convenience query).

        ``created_by`` was removed from the ``schools`` table; this now
        returns *all* schools so that a super-admin dashboard still works.
        """
        result = await self.session.execute(
            select(School)
            .order_by(School.created_at.desc())
        )
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Dashboard & Onboarding helpers
    # ------------------------------------------------------------------

    async def get_dashboard_kpis(
        self,
        school_id: int,
    ) -> dict[str, Any]:
        """
        Return lightweight KPI counters for the admin dashboard.

        Counts:
        - ``total_profiles`` — active profiles in the school
        - ``total_academic_years`` — total years defined
        - ``active_academic_year`` — name of the currently active year (or ``None``)
        - ``has_payment_configured`` — whether Razorpay keys are set

        Returns:
            Dict with the four KPI keys.
        """
        school = await self.get_with_years(school_id)
        if school is None:
            return {
                "total_profiles": 0,
                "total_academic_years": 0,
                "active_academic_year": None,
                "has_payment_configured": False,
            }

        profile_count_stmt = (
            select(func.count())
            .select_from(Profile)
            .where(Profile.school_id == school_id, Profile.is_active.is_(True))
        )
        profile_count = (await self.session.execute(profile_count_stmt)).scalar_one()

        active_year_name: str | None = None
        for yr in school.academic_years:
            if yr.is_active:
                active_year_name = yr.name
                break

        return {
            "total_profiles": profile_count,
            "total_academic_years": len(school.academic_years),
            "active_academic_year": active_year_name,
            "has_payment_configured": school.razorpay_key_id_encrypted is not None,
        }

    async def get_onboarding_status(
        self,
        school_id: int,
    ) -> dict[str, bool]:
        """
        Return a checklist of onboarding milestones.

        Steps:
        - ``school_profile_complete`` — name, city, state are non-null
        - ``academic_year_created`` — at least one academic year exists
        - ``payment_configured`` — Razorpay key-id is set
        - ``first_staff_added`` — at least one non-admin profile exists

        Returns:
            Dict mapping milestone names to booleans.
        """
        school = await self.get_with_years(school_id)
        if school is None:
            return {
                "school_profile_complete": False,
                "academic_year_created": False,
                "payment_configured": False,
                "first_staff_added": False,
            }

        profile_complete = all([school.name, school.city, school.state])
        academic_year_created = len(school.academic_years) > 0
        payment_configured = school.razorpay_key_id_encrypted is not None

        staff_count_stmt = (
            select(func.count())
            .select_from(Profile)
            .where(Profile.school_id == school_id, Profile.is_active.is_(True))
        )
        staff_count = (await self.session.execute(staff_count_stmt)).scalar_one()

        return {
            "school_profile_complete": profile_complete,
            "academic_year_created": academic_year_created,
            "payment_configured": payment_configured,
            "first_staff_added": staff_count > 1,  # excludes the admin themselves
        }

    async def get_activity_feed(
        self,
        school_id: int,
        limit: int = 20,
    ) -> list[AuditLog]:
        """
        Return the most recent audit entries for a school (via profile join).

        Suitable for the admin dashboard "recent activity" widget.

        Args:
            school_id: Tenant isolation key (matched via profiles).
            limit: Maximum entries to return.

        Returns:
            List of :class:`AuditLog` instances, newest first.
        """
        stmt = (
            select(AuditLog)
            .join(Profile, AuditLog.user_id == Profile.user_id)
            .where(Profile.school_id == school_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def upload_logo(
        self,
        school_id: int,
        logo_url: str,
    ) -> School | None:
        """
        Set the ``logo_url`` for a school.

        Args:
            school_id: School to update.
            logo_url: Public URL of the uploaded logo.

        Returns:
            Updated :class:`School` or ``None`` if not found.
        """
        return await self.update_school(school_id, {"logo_url": logo_url})


# ======================================================================
# 2. ProfileRepository
# ======================================================================


class ProfileRepository(BaseRepository[Profile]):
    """
    Data-access layer for the :class:`Profile` model (user identity).

    Every query on ``profiles`` filters by ``school_id`` to enforce
    multi-tenant isolation.

    .. note::
        The ``Profile`` table does not carry its own ``email`` column —
        email lives in Supabase ``auth.users``.  Methods that search by
        name (``first_name`` / ``last_name``) are provided instead.
    """

    model = Profile
    pk_field = "user_id"
    school_id_field = "school_id"
    supports_soft_delete = False    # Profile uses is_active, not SoftDeleteMixin
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_profile(
        self, user_id: UUID, school_id: int | None = None,
    ) -> Profile | None:
        """
        Get a profile by user_id, optionally within a school.

        Args:
            user_id: Supabase ``auth.users.id``.
            school_id: Tenant isolation key.  Pass ``None`` for
                cross-school admin lookups (e.g. admin password reset).

        Returns:
            :class:`Profile` or ``None``.
        """
        if school_id is None:
            raise ValueError("school_id is required — cross-tenant queries are not permitted")
        if school_id is not None:
            return await self.get(user_id, school_id=school_id)
        # Cross-school lookup — used only by admin operations
        stmt = select(Profile).where(Profile.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_profile_with_roles(
        self, user_id: UUID, school_id: int,
    ) -> Profile | None:
        """
        Get a profile with roles eager-loaded.

        Args:
            user_id: Supabase ``auth.users.id``.
            school_id: Tenant isolation key.

        Returns:
            :class:`Profile` with ``user_roles`` pre-loaded, or ``None``.
        """
        stmt = (
            select(Profile)
            .where(
                Profile.user_id == user_id,
                Profile.school_id == school_id,
            )
            .options(selectinload(Profile.user_roles).selectinload(UserRole.role))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_profiles(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
    ) -> list[Profile]:
        """
        List profiles with pagination and optional status filter.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            is_active: Optional active-status filter.

        Returns:
            List of :class:`Profile` instances.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.list(
            school_id=school_id, limit=limit, offset=offset, filters=filters,
        )

    async def search_profiles_by_name(
        self,
        school_id: int,
        search_term: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Profile]:
        """
        Search profiles by first or last name (case-insensitive ILIKE).

        Args:
            school_id: Tenant isolation key.
            search_term: Partial name to search for.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            Matching :class:`Profile` instances.
        """
        pattern = f"%{search_term}%"
        stmt = (
            select(Profile)
            .where(
                Profile.school_id == school_id,
                (Profile.first_name.ilike(pattern)) | (Profile.last_name.ilike(pattern)),
            )
            .order_by(Profile.first_name)
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_profile(
        self,
        user_id: UUID,
        school_id: int,
        profile_data: dict[str, Any],
    ) -> Profile:
        """
        Create a new user profile.

        Args:
            user_id: Supabase ``auth.users.id``.
            school_id: Owning school.
            profile_data: Additional column values.

        Returns:
            Newly created :class:`Profile`.

        Raises:
            DuplicateResourceError: On duplicate ``user_id``.
        """
        return await self.create(
            {"user_id": user_id, "school_id": school_id, **profile_data},
            resource_type="Profile",
            conflicting_field="user_id",
        )

    async def update_profile(
        self, user_id: UUID, school_id: int, updates: dict[str, Any],
    ) -> Profile | None:
        """
        Update an existing profile.

        Args:
            user_id: Target user.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`Profile`, or ``None`` if not found.
        """
        return await self.update(user_id, updates, school_id=school_id)

    async def delete_profile(
        self, user_id: UUID, school_id: int,
    ) -> bool:
        """
        Hard-delete a profile.

        In most cases, prefer ``deactivate_profile`` instead.

        Args:
            user_id: Target user.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(user_id, school_id=school_id, hard=True)

    async def deactivate_profile(
        self, user_id: UUID, school_id: int,
    ) -> None:
        """
        Deactivate a profile (sets ``is_active = False``).

        The ``Profile`` model does not include ``SoftDeleteMixin``.
        Deactivation via ``is_active`` is the supported mechanism.

        Args:
            user_id: Target user.
            school_id: Tenant isolation key.
        """
        stmt = (
            update(Profile)
            .where(
                Profile.user_id == user_id,
                Profile.school_id == school_id,
            )
            .values(is_active=False)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def count_profiles(
        self,
        school_id: int,
        is_active: bool | None = None,
    ) -> int:
        """
        Count profiles in a school.

        Args:
            school_id: Tenant isolation key.
            is_active: Optional active-status filter.

        Returns:
            Number of matching profiles.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)

    async def exists_profile(self, user_id: UUID, school_id: int) -> bool:
        """
        Check whether a profile exists for the given user in the school.

        Args:
            user_id: Supabase ``auth.users.id``.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if the profile exists.
        """
        return await self.exists(user_id, school_id=school_id)

    async def update_last_login(
        self, user_id: UUID, school_id: int,
    ) -> None:
        """
        No-op — ``last_login_at`` column no longer exists on profiles.

        Retained for API compatibility with callers that still invoke it.
        """
        return

    async def get_profile_by_phone(
        self, phone_number: str, school_id: int,
    ) -> Profile | None:
        """
        Look up a profile by phone number within a school.

        Used by the OTP forgot-password flow in the Auth module to
        resolve a user's identity from their registered phone number.

        Args:
            phone_number: The phone number to search for.
            school_id: Tenant isolation key.

        Returns:
            :class:`Profile` or ``None`` if no matching profile exists.
        """
        stmt = (
            select(Profile)
            .where(
                Profile.phone_number == phone_number,
                Profile.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_auth_email_for_user(self, user_id: UUID) -> str | None:
        """Return primary email from ``auth.users`` (login identity lives there)."""
        q = await self.session.execute(
            text("SELECT email FROM auth.users WHERE id = :uid LIMIT 1"),
            {"uid": user_id},
        )
        row = q.first()
        return row[0] if row else None

    async def get_profile_by_username(
        self, username: str, school_id: int,
    ) -> Profile | None:
        """
        Look up a profile by internal dummy-email username within a school.

        Resolves via ``auth.users.email`` (``{username}.{school_id}@acadion.internal``)
        joined to ``profiles`` — there is no ``profiles.username`` column.
        """
        dummy_email = f"{username}.{school_id}@acadion.internal"
        q = await self.session.execute(
            text(
                """
                SELECT p.user_id
                FROM profiles p
                INNER JOIN auth.users u ON u.id = p.user_id
                WHERE p.school_id = :school_id AND u.email = :email
                LIMIT 1
                """
            ),
            {"school_id": school_id, "email": dummy_email},
        )
        row = q.first()
        if row is None:
            return None
        uid = row[0]
        stmt = select(Profile).where(
            Profile.user_id == uid,
            Profile.school_id == school_id,
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def bulk_create_profiles(
        self,
        profiles_data: list[dict[str, Any]],
    ) -> list[Profile]:
        """
        Bulk-create multiple profiles in a single flush.

        Useful for school onboarding (importing staff, students, parents).

        Args:
            profiles_data: List of column → value dicts (each must include
                ``user_id`` and ``school_id``).

        Returns:
            List of newly created :class:`Profile` instances.

        Raises:
            DuplicateResourceError: If any profile violates a unique constraint.
        """
        return await self.bulk_create(profiles_data, resource_type="Profile")

    # ------------------------------------------------------------------
    # Filtered listing & deactivation helpers
    # ------------------------------------------------------------------

    async def list_profiles_filtered(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
        role_name: str | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Profile]:
        """
        List profiles with optional filters (active flag, role, free-text search).

        Args:
            school_id: Tenant isolation key.
            is_active: ``True``/``False`` to filter; ``None`` returns all.
            role_name: Filter to profiles holding this role (via ``user_roles``).
            search: Case-insensitive substring match on ``first_name`` or
                ``last_name``.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of :class:`Profile` instances.
        """
        stmt = (
            select(Profile)
            .where(Profile.school_id == school_id)
        )

        if is_active is not None:
            stmt = stmt.where(Profile.is_active.is_(is_active))

        if role_name is not None:
            stmt = (
                stmt
                .join(UserRole, Profile.user_id == UserRole.user_id)
                .join(Role, UserRole.role_id == Role.role_id)
                .where(Role.role_name == role_name)
            )

        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(
                Profile.first_name.ilike(pattern)
                | Profile.last_name.ilike(pattern)
            )

        stmt = stmt.order_by(Profile.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def deactivate_and_revoke_all_roles(
        self,
        user_id: UUID,
        school_id: int,
    ) -> bool:
        """
        Deactivate a profile and remove all its role assignments atomically.

        Args:
            user_id: Profile to deactivate.
            school_id: Tenant isolation key — ensures profile belongs to school.

        Returns:
            ``True`` if the profile existed and was deactivated.
        """
        profile = await self.get_by_school(user_id, school_id)
        if profile is None:
            return False

        profile.is_active = False

        # Revoke every role assignment
        revoke_stmt = (
            delete(UserRole)
            .where(UserRole.user_id == user_id)
        )
        await self.session.execute(revoke_stmt)
        await self.session.flush()
        return True


# ======================================================================
# 3. RoleRepository
# ======================================================================


class RoleRepository(BaseRepository[Role]):
    """
    Data-access layer for :class:`Role` and :class:`UserRole` (RBAC).

    ``roles_definition`` is a **global** table — no ``school_id`` filter.
    ``user_roles`` is also global (composite PK: ``user_id, role_id``).
    """

    model = Role
    pk_field = "role_id"
    school_id_field = None          # Global table
    supports_soft_delete = False
    default_order_field = "role_id"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Role (global)
    # ------------------------------------------------------------------

    async def get_role(self, role_id: int) -> Role | None:
        """
        Get a role by its primary key.

        Args:
            role_id: Role identifier.

        Returns:
            :class:`Role` or ``None``.
        """
        return await self.get(role_id)

    async def get_role_by_name(self, role_name: str) -> Role | None:
        """
        Get a role by its unique name (e.g. ``'teacher'``, ``'admin'``).

        Args:
            role_name: Exact role name.

        Returns:
            :class:`Role` or ``None``.
        """
        stmt = select(Role).where(Role.role_name == role_name)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_roles(self) -> list[Role]:
        """
        List all platform roles.

        Returns:
            List of :class:`Role` instances.
        """
        return await self.list()

    async def exists_role(self, role_id: int) -> bool:
        """
        Check whether a role exists.

        Args:
            role_id: Role identifier.

        Returns:
            ``True`` if the role exists.
        """
        return await self.exists(role_id)

    async def exists_role_by_name(self, role_name: str) -> bool:
        """
        Check whether a role exists by name.

        Args:
            role_name: Role name.

        Returns:
            ``True`` if the role exists.
        """
        return await self.exists_by(role_name=role_name)

    # ------------------------------------------------------------------
    # UserRole
    # ------------------------------------------------------------------

    async def get_user_roles(self, user_id: UUID) -> list[UserRole]:
        """
        Get all role assignments for a user.

        Eager-loads the :class:`Role` relationship so callers can access
        ``user_role.role.role_name`` without additional queries.

        Args:
            user_id: Target user.

        Returns:
            List of :class:`UserRole` instances.
        """
        stmt = (
            select(UserRole)
            .where(UserRole.user_id == user_id)
            .options(selectinload(UserRole.role))
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def assign_role(
        self,
        user_id: UUID,
        role_id: int,
    ) -> UserRole:
        """
        Assign a role to a user (idempotent).

        Uses ``INSERT … ON CONFLICT DO NOTHING`` so the operation is safe
        whether the row is brand-new or was already inserted by the
        ``assign_role_on_profile_create`` DB trigger.  No ``IntegrityError``
        is ever raised, and the session transaction is never disturbed.

        Args:
            user_id: User receiving the role.
            role_id: Role to assign.

        Returns:
            The :class:`UserRole` record (new or pre-existing).
        """
        from sqlalchemy import text
        await self.session.execute(
            text(
                "INSERT INTO user_roles (user_id, role_id, assigned_at) "
                "VALUES (:user_id, :role_id, NOW()) "
                "ON CONFLICT (user_id, role_id) DO NOTHING"
            ),
            {"user_id": str(user_id), "role_id": role_id},
        )
        stmt = select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def revoke_role(self, user_id: UUID, role_id: int) -> None:
        """
        Remove a role from a user.

        Args:
            user_id: Target user.
            role_id: Role to remove.
        """
        stmt = delete(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role_id,
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def has_role(self, user_id: UUID, role_name: str) -> bool:
        """
        Check if a user has a specific role (by role name).

        Performs a JOIN from ``user_roles`` → ``roles_definition``.

        Args:
            user_id: Target user.
            role_name: Role name to check (e.g. ``'admin'``).

        Returns:
            ``True`` if the user holds the role.
        """
        stmt = (
            select(func.count())
            .select_from(UserRole)
            .join(Role, UserRole.role_id == Role.role_id)
            .where(
                UserRole.user_id == user_id,
                Role.role_name == role_name,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def list_users_with_role(
        self, role_name: str, school_id: int,
    ) -> list[Profile]:
        """
        List all users with a specific role within a school.

        Joins ``user_roles`` → ``roles_definition`` → ``profiles``
        and filters by ``school_id``.

        Args:
            role_name: Role name to filter by.
            school_id: Tenant isolation key.

        Returns:
            List of :class:`Profile` instances holding the role.
        """
        stmt = (
            select(Profile)
            .join(UserRole, Profile.user_id == UserRole.user_id)
            .join(Role, UserRole.role_id == Role.role_id)
            .where(
                Role.role_name == role_name,
                Profile.school_id == school_id,
            )
            .order_by(Profile.first_name)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_assign_roles(
        self,
        assignments: list[dict[str, Any]],
    ) -> list[UserRole]:
        """
        Bulk-assign roles to multiple users.

        Each dict should contain ``user_id`` and ``role_id``.

        Args:
            assignments: List of role assignment dicts.

        Returns:
            List of newly created :class:`UserRole` records.

        Raises:
            DuplicateResourceError: If any assignment already exists.
        """
        try:
            instances = [UserRole(**data) for data in assignments]
            self.session.add_all(instances)
            await self.session.flush()
            for inst in instances:
                await self.session.refresh(inst)
            return instances
        except IntegrityError as exc:
            await self.session.rollback()
            raise DuplicateResourceError(
                resource_type="UserRole",
                conflicting_field="user_id, role_id",
            ) from exc


# ======================================================================
# 5. ModuleRepository
# ======================================================================


class ModuleRepository(BaseRepository[Module]):
    """
    Data-access layer for :class:`Module` and :class:`SchoolModule`
    (module subscriptions).

    ``modules`` is a **global** catalogue — no ``school_id`` filter.
    ``school_modules`` is school-scoped.
    """

    model = Module
    pk_field = "id"
    school_id_field = None          # Global catalogue
    supports_soft_delete = False
    default_order_field = "name"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Module (global)
    # ------------------------------------------------------------------

    async def get_module(self, module_id: int) -> Module | None:
        """
        Get a module by ID.

        Args:
            module_id: Module identifier.

        Returns:
            :class:`Module` or ``None``.
        """
        return await self.get(module_id)

    async def get_module_by_slug(self, slug: str) -> Module | None:
        """
        Get a module by slug (e.g. ``'academics'``, ``'finance'``).

        Args:
            slug: URL-safe module identifier.

        Returns:
            :class:`Module` or ``None``.
        """
        stmt = select(Module).where(Module.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_modules(
        self,
        is_ai_powered: bool | None = None,
        default_enabled: bool | None = None,
    ) -> list[Module]:
        """
        List all platform modules.

        Args:
            is_ai_powered: Filter on AI-powered flag.
            default_enabled: Filter on default-enabled flag.

        Returns:
            List of :class:`Module` instances.
        """
        filters: dict[str, Any] = {}
        if is_ai_powered is not None:
            filters["is_ai_powered"] = is_ai_powered
        if default_enabled is not None:
            filters["default_enabled"] = default_enabled
        return await self.list(filters=filters)

    async def exists_module(self, module_id: int) -> bool:
        """Check whether a module exists by ID."""
        return await self.exists(module_id)

    async def exists_module_by_slug(self, slug: str) -> bool:
        """Check whether a module exists by slug."""
        return await self.exists_by(slug=slug)

    # ------------------------------------------------------------------
    # SchoolModule (school-scoped)
    # ------------------------------------------------------------------

    async def get_school_module(
        self, school_id: int, module_id: int,
    ) -> SchoolModule | None:
        """
        Get a school's subscription to a specific module.

        Args:
            school_id: Tenant isolation key.
            module_id: Module identifier.

        Returns:
            :class:`SchoolModule` or ``None``.
        """
        stmt = select(SchoolModule).where(
            SchoolModule.school_id == school_id,
            SchoolModule.module_id == module_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_school_modules(
        self, school_id: int, enabled_only: bool = True,
    ) -> list[SchoolModule]:
        """
        List all module subscriptions for a school.

        Args:
            school_id: Tenant isolation key.
            enabled_only: If ``True``, return only enabled modules.

        Returns:
            List of :class:`SchoolModule` instances (with ``module``
            eager-loaded via the model's default ``selectin``).
        """
        stmt = select(SchoolModule).where(
            SchoolModule.school_id == school_id,
        )

        if enabled_only:
            stmt = stmt.where(SchoolModule.enabled.is_(True))

        stmt = stmt.order_by(SchoolModule.created_at)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def enable_module(
        self,
        school_id: int,
        module_id: int,
        plan: str,
        enabled_by: UUID,
        settings: dict[str, Any] | None = None,
    ) -> SchoolModule:
        """
        Enable a module for a school (create or update the subscription).

        If a ``SchoolModule`` row already exists, it is updated.
        Otherwise a new row is created.

        Args:
            school_id: Target school.
            module_id: Module to enable.
            plan: Subscription tier (basic / pro / enterprise / trial / custom).
            enabled_by: User performing the action.
            settings: Optional per-school module settings.

        Returns:
            The :class:`SchoolModule` record.
        """
        stmt = select(SchoolModule).where(
            SchoolModule.school_id == school_id,
            SchoolModule.module_id == module_id,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing is not None:
            existing.enabled = True
            existing.plan = plan
            existing.enabled_by = enabled_by
            existing.enabled_at = dt.datetime.now(dt.timezone.utc)
            if settings is not None:
                existing.settings = settings
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        school_module = SchoolModule(
            school_id=school_id,
            module_id=module_id,
            enabled=True,
            plan=plan,
            enabled_by=enabled_by,
            enabled_at=dt.datetime.now(dt.timezone.utc),
            settings=settings or {},
        )
        self.session.add(school_module)
        await self.session.flush()
        await self.session.refresh(school_module)
        return school_module

    async def disable_module(self, school_id: int, module_id: int) -> None:
        """
        Disable a module for a school.

        Args:
            school_id: Target school.
            module_id: Module to disable.
        """
        stmt = (
            update(SchoolModule)
            .where(
                SchoolModule.school_id == school_id,
                SchoolModule.module_id == module_id,
            )
            .values(enabled=False)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def is_module_enabled(
        self, school_id: int, module_slug: str,
    ) -> bool:
        """
        Check whether a module is enabled for a school.

        Used by the ``@require_module()`` dependency guard.  Checks both
        ``enabled = True`` and that the subscription has not expired.

        Args:
            school_id: Tenant isolation key.
            module_slug: Module slug (e.g. ``'academics'``).

        Returns:
            ``True`` if the module is active and not expired.
        """
        now = dt.datetime.now(dt.timezone.utc)
        stmt = (
            select(
                func.count().label("cnt"),
                SchoolModule.expires_at,
            )
            .join(Module, SchoolModule.module_id == Module.id)
            .where(
                SchoolModule.school_id == school_id,
                Module.slug == module_slug,
                SchoolModule.enabled.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        row = result.one_or_none()

        if row is None or row.cnt == 0:
            return False

        # Check expiry if set
        return not (row.expires_at is not None and row.expires_at < now)

    async def exists_school_module(
        self, school_id: int, module_id: int,
    ) -> bool:
        """Check whether a school-module subscription exists."""
        stmt = (
            select(func.count())
            .select_from(SchoolModule)
            .where(
                SchoolModule.school_id == school_id,
                SchoolModule.module_id == module_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def update_module_plan(
        self, school_id: int, module_id: int, plan: str,
    ) -> SchoolModule | None:
        """
        Update a school-module subscription plan.

        Args:
            school_id: Tenant isolation key.
            module_id: Module whose plan is changing.
            plan: New plan tier (basic / pro / enterprise / trial / custom).

        Returns:
            Updated :class:`SchoolModule`, or ``None`` if not found.
        """
        stmt = select(SchoolModule).where(
            SchoolModule.school_id == school_id,
            SchoolModule.module_id == module_id,
        )
        result = await self.session.execute(stmt)
        school_module = result.scalar_one_or_none()
        if school_module is None:
            return None

        school_module.plan = plan
        await self.session.flush()
        await self.session.refresh(school_module)
        return school_module

    async def count_school_modules(
        self, school_id: int, enabled_only: bool = True,
    ) -> int:
        """
        Count module subscriptions for a school.

        Args:
            school_id: Tenant isolation key.
            enabled_only: If ``True``, count only enabled modules.

        Returns:
            Number of matching subscriptions.
        """
        stmt = (
            select(func.count())
            .select_from(SchoolModule)
            .where(SchoolModule.school_id == school_id)
        )
        if enabled_only:
            stmt = stmt.where(SchoolModule.enabled.is_(True))
        result = await self.session.execute(stmt)
        return result.scalar_one()


# ======================================================================
# 7. AIQuotaRepository
# ======================================================================


class AIQuotaRepository(BaseRepository[SchoolAIQuota]):
    """
    Data-access layer for :class:`SchoolAIQuota` and :class:`AIUsageRecord`.

    Handles AI quota management and usage logging.

    ``AIUsageRecord`` is a **partitioned table** — queries hit the parent
    table and PostgreSQL routes to the correct monthly partition
    automatically.
    """

    model = SchoolAIQuota
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Quota
    # ------------------------------------------------------------------

    async def get_quota(self, school_id: int) -> SchoolAIQuota | None:
        """
        Get the AI quota configuration for a school.

        Args:
            school_id: Tenant isolation key.

        Returns:
            :class:`SchoolAIQuota` or ``None``.
        """
        stmt = select(SchoolAIQuota).where(
            SchoolAIQuota.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_quota(
        self, school_id: int, quota_data: dict[str, Any],
    ) -> SchoolAIQuota:
        """
        Create an AI quota configuration for a school.

        Each school may have at most one quota row (UNIQUE constraint on
        ``school_id``).

        Args:
            school_id: Target school.
            quota_data: Quota settings.

        Returns:
            Newly created :class:`SchoolAIQuota`.

        Raises:
            DuplicateResourceError: If the school already has a quota row.
        """
        return await self.create(
            {"school_id": school_id, **quota_data},
            resource_type="SchoolAIQuota",
            conflicting_field="school_id",
        )

    async def update_quota(
        self, school_id: int, updates: dict[str, Any],
    ) -> SchoolAIQuota | None:
        """
        Update quota settings for a school.

        Args:
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`SchoolAIQuota`, or ``None`` if not found.
        """
        stmt = select(SchoolAIQuota).where(
            SchoolAIQuota.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        quota = result.scalar_one_or_none()
        if quota is None:
            return None

        for key, value in updates.items():
            setattr(quota, key, value)

        await self.session.flush()
        await self.session.refresh(quota)
        return quota

    async def increment_usage(
        self,
        school_id: int,
        credits_consumed: int,
        cost_usd: float,
    ) -> None:
        """
        Atomically increment monthly usage counters (thread-safe).

        Uses ``UPDATE … SET col = col + value`` to avoid read-modify-write
        race conditions under concurrent requests.

        Args:
            school_id: Tenant isolation key.
            credits_consumed: Number of credits consumed.
            cost_usd: Dollar cost incurred.
        """
        stmt = (
            update(SchoolAIQuota)
            .where(SchoolAIQuota.school_id == school_id)
            .values(
                credits_used_current_month=(
                    SchoolAIQuota.credits_used_current_month + credits_consumed
                ),
                usd_spent_current_month=(
                    SchoolAIQuota.usd_spent_current_month + cost_usd
                ),
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def reset_monthly_usage(self, school_id: int) -> None:
        """
        Reset monthly usage counters (run on the 1st of the month).

        Args:
            school_id: Tenant isolation key.
        """
        stmt = (
            update(SchoolAIQuota)
            .where(SchoolAIQuota.school_id == school_id)
            .values(
                credits_used_current_month=0,
                usd_spent_current_month=0,
                last_reset_at=func.now(),
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def check_quota_available(
        self, school_id: int, credits_needed: int,
    ) -> bool:
        """
        Check if a school has enough quota remaining.

        Args:
            school_id: Tenant isolation key.
            credits_needed: Credits the upcoming call will consume.

        Returns:
            ``True`` if ``credits_used + credits_needed ≤ ai_credits_monthly``.
        """
        stmt = select(
            SchoolAIQuota.ai_credits_monthly,
            SchoolAIQuota.credits_used_current_month,
        ).where(SchoolAIQuota.school_id == school_id)
        result = await self.session.execute(stmt)
        row = result.one_or_none()

        if row is None:
            return False

        monthly_limit, used = row
        return (used + credits_needed) <= monthly_limit

    async def exists_quota(self, school_id: int) -> bool:
        """
        Check whether a quota configuration exists for a school.

        Args:
            school_id: Tenant isolation key.

        Returns:
            ``True`` if the quota row exists.
        """
        return await self.exists_by(school_id=school_id)

    # ------------------------------------------------------------------
    # Usage Records (partitioned table)
    # ------------------------------------------------------------------

    async def log_usage(self, usage_data: dict[str, Any]) -> AIUsageRecord:
        """
        Log a single AI feature invocation.

        PostgreSQL automatically routes the INSERT to the correct monthly
        partition based on ``created_at``.

        Args:
            usage_data: Column values for the usage record.

        Returns:
            The newly created :class:`AIUsageRecord`.
        """
        record = AIUsageRecord(**usage_data)
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_usage_records(
        self,
        school_id: int,
        limit: int = 100,
        offset: int = 0,
        start_date: dt.datetime | None = None,
        end_date: dt.datetime | None = None,
    ) -> list[AIUsageRecord]:
        """
        List AI usage records with date-range filtering.

        Including ``created_at`` in the WHERE clause enables PostgreSQL
        partition pruning.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            start_date: Inclusive lower bound on ``created_at``.
            end_date: Inclusive upper bound on ``created_at``.

        Returns:
            List of :class:`AIUsageRecord` instances.
        """
        stmt = (
            select(AIUsageRecord)
            .where(AIUsageRecord.school_id == school_id)
            .order_by(AIUsageRecord.created_at.desc())
        )

        if start_date is not None:
            stmt = stmt.where(AIUsageRecord.created_at >= start_date)
        if end_date is not None:
            stmt = stmt.where(AIUsageRecord.created_at <= end_date)

        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_usage_records(
        self,
        school_id: int,
        start_date: dt.datetime | None = None,
        end_date: dt.datetime | None = None,
    ) -> int:
        """
        Count AI usage records for a school within an optional date range.

        Args:
            school_id: Tenant isolation key.
            start_date: Inclusive lower bound on ``created_at``.
            end_date: Inclusive upper bound on ``created_at``.

        Returns:
            Number of matching usage records.
        """
        stmt = (
            select(func.count())
            .select_from(AIUsageRecord)
            .where(AIUsageRecord.school_id == school_id)
        )
        if start_date is not None:
            stmt = stmt.where(AIUsageRecord.created_at >= start_date)
        if end_date is not None:
            stmt = stmt.where(AIUsageRecord.created_at <= end_date)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_monthly_usage_summary(
        self,
        school_id: int,
        year: int,
        month: int,
    ) -> dict[str, Any]:
        """
        Get aggregated usage statistics for a specific month.

        Returns a dictionary with:
        - ``total_credits``: Sum of credits consumed
        - ``total_cost_usd``: Sum of actual cost
        - ``total_requests``: Number of records
        - ``by_feature``: Per-feature breakdown

        Date-range filtering enables partition pruning.

        Args:
            school_id: Tenant isolation key.
            year: Calendar year (e.g. 2026).
            month: Calendar month (1–12).

        Returns:
            Aggregated usage summary dict.
        """
        start = dt.datetime(year, month, 1, tzinfo=dt.timezone.utc)
        if month == 12:
            end = dt.datetime(year + 1, 1, 1, tzinfo=dt.timezone.utc)
        else:
            end = dt.datetime(year, month + 1, 1, tzinfo=dt.timezone.utc)

        # Overall aggregates
        stmt_total = select(
            func.coalesce(func.sum(AIUsageRecord.credits_used), 0).label(
                "total_credits",
            ),
            func.coalesce(func.sum(AIUsageRecord.actual_cost_usd), 0).label(
                "total_cost_usd",
            ),
            func.count().label("total_requests"),
        ).where(
            AIUsageRecord.school_id == school_id,
            AIUsageRecord.created_at >= start,
            AIUsageRecord.created_at < end,
        )
        total_result = await self.session.execute(stmt_total)
        totals = total_result.one()

        # Per-feature breakdown
        stmt_by_feature = (
            select(
                AIUsageRecord.feature,
                func.sum(AIUsageRecord.credits_used).label("credits"),
                func.sum(AIUsageRecord.actual_cost_usd).label("cost_usd"),
                func.count().label("requests"),
            )
            .where(
                AIUsageRecord.school_id == school_id,
                AIUsageRecord.created_at >= start,
                AIUsageRecord.created_at < end,
            )
            .group_by(AIUsageRecord.feature)
        )
        feature_result = await self.session.execute(stmt_by_feature)
        by_feature = {
            row.feature: {
                "credits": int(row.credits or 0),
                "cost_usd": float(row.cost_usd or 0),
                "requests": row.requests,
            }
            for row in feature_result.all()
        }

        return {
            "total_credits": int(totals.total_credits),
            "total_cost_usd": float(totals.total_cost_usd),
            "total_requests": totals.total_requests,
            "by_feature": by_feature,
        }

    async def bulk_log_usage(
        self, records: list[dict[str, Any]],
    ) -> list[AIUsageRecord]:
        """
        Bulk-log multiple AI usage records in a single flush.

        Useful for batch processing or replay scenarios.

        Args:
            records: List of column → value dicts for usage records.

        Returns:
            List of newly created :class:`AIUsageRecord` instances.
        """
        instances = [AIUsageRecord(**data) for data in records]
        self.session.add_all(instances)
        await self.session.flush()
        return instances


# ======================================================================
# 8. ServiceAPIKeyRepository
# ======================================================================


class ServiceAPIKeyRepository(BaseRepository[ServiceAPIKey]):
    """
    Data-access layer for :class:`ServiceAPIKey` (encrypted API key vault).

    Keys may be **platform-wide** (``school_id IS NULL``) or
    **school-scoped** (``school_id`` is set).
    """

    model = ServiceAPIKey
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_key(self, key_id: int) -> ServiceAPIKey | None:
        """
        Get an API key by its primary key.

        Args:
            key_id: Key identifier.

        Returns:
            :class:`ServiceAPIKey` or ``None``.
        """
        return await self.get(key_id)

    async def get_active_key(
        self, school_id: int | None, key_type: str,
    ) -> ServiceAPIKey | None:
        """
        Get the currently active key for a service type.

        For platform-wide keys, pass ``school_id=None``.

        Args:
            school_id: Owning school (``None`` for platform keys).
            key_type: Service type (e.g. ``'razorpay'``, ``'openrouter'``).

        Returns:
            Active :class:`ServiceAPIKey` or ``None``.
        """
        stmt = select(ServiceAPIKey).where(
            ServiceAPIKey.key_type == key_type,
            ServiceAPIKey.is_active.is_(True),
        )

        if school_id is not None:
            stmt = stmt.where(ServiceAPIKey.school_id == school_id)
        else:
            stmt = stmt.where(ServiceAPIKey.school_id.is_(None))

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_keys(
        self,
        school_id: int | None = None,
        key_type: str | None = None,
        is_active: bool | None = None,
    ) -> list[ServiceAPIKey]:
        """
        List API keys with optional filters.

        Args:
            school_id: Filter by school (``None`` for platform-wide only).
            key_type: Filter by service type.
            is_active: Filter by active status.

        Returns:
            List of :class:`ServiceAPIKey` instances.
        """
        stmt = select(ServiceAPIKey).order_by(ServiceAPIKey.created_at.desc())

        if school_id is not None:
            stmt = stmt.where(ServiceAPIKey.school_id == school_id)
        if key_type is not None:
            stmt = stmt.where(ServiceAPIKey.key_type == key_type)
        if is_active is not None:
            stmt = stmt.where(ServiceAPIKey.is_active == is_active)  # noqa: E712

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_key(
        self, key_data: dict[str, Any],
    ) -> ServiceAPIKey:
        """
        Create a new API key entry.

        Args:
            key_data: Column values (must include encrypted payloads).

        Returns:
            Newly created :class:`ServiceAPIKey`.

        Raises:
            DuplicateResourceError: On unique-constraint violation.
        """
        return await self.create(
            key_data,
            resource_type="ServiceAPIKey",
            conflicting_field="key_type",
        )

    async def rotate_key(
        self,
        key_id: int,
        new_encrypted_key: bytes,
        new_encrypted_secret: bytes | None = None,
        school_id: int | None = None,
    ) -> ServiceAPIKey | None:
        """
        Rotate an API key.

        Moves the current ``active_key`` to ``previous_key`` and sets the
        new encrypted values.  Updates ``last_rotated_at``.

        Args:
            key_id: Key to rotate.
            new_encrypted_key: New AES-encrypted API key.
            new_encrypted_secret: New AES-encrypted API secret (optional).
            school_id: Tenant isolation key.  Pass ``None`` only for
                platform-level keys (super-admin operations).

        Returns:
            Rotated :class:`ServiceAPIKey`, or ``None`` if not found.
        """
        stmt = select(ServiceAPIKey).where(ServiceAPIKey.id == key_id)
        if school_id is not None:
            stmt = stmt.where(ServiceAPIKey.school_id == school_id)
        else:
            stmt = stmt.where(ServiceAPIKey.school_id.is_(None))
        result = await self.session.execute(stmt)
        key = result.scalar_one_or_none()
        if key is None:
            return None

        # Preserve the current key as the previous key
        key.previous_key = key.active_key
        key.active_key = new_encrypted_key
        key.api_key_encrypted = new_encrypted_key
        if new_encrypted_secret is not None:
            key.api_secret_encrypted = new_encrypted_secret
        key.last_rotated_at = dt.datetime.now(dt.timezone.utc)

        await self.session.flush()
        await self.session.refresh(key)
        return key

    async def deactivate_key(
        self, key_id: int, school_id: int | None = None,
    ) -> None:
        """
        Deactivate an API key.

        Args:
            key_id: Key to deactivate.
            school_id: Tenant isolation key.  Pass ``None`` only for
                platform-level keys (super-admin operations).
        """
        stmt = (
            update(ServiceAPIKey)
            .where(ServiceAPIKey.id == key_id)
        )
        if school_id is not None:
            stmt = stmt.where(ServiceAPIKey.school_id == school_id)
        else:
            stmt = stmt.where(ServiceAPIKey.school_id.is_(None))
        stmt = stmt.values(is_active=False)
        await self.session.execute(stmt)
        await self.session.flush()

    async def exists_key(self, key_id: int) -> bool:
        """Check whether an API key exists by ID."""
        return await self.exists(key_id)

    async def exists_active_key(
        self, school_id: int | None, key_type: str,
    ) -> bool:
        """
        Check whether an active key exists for a service type.

        Args:
            school_id: Owning school (``None`` for platform keys).
            key_type: Service type.

        Returns:
            ``True`` if an active key exists.
        """
        stmt = (
            select(func.count())
            .select_from(ServiceAPIKey)
            .where(
                ServiceAPIKey.key_type == key_type,
                ServiceAPIKey.is_active.is_(True),
            )
        )
        if school_id is not None:
            stmt = stmt.where(ServiceAPIKey.school_id == school_id)
        else:
            stmt = stmt.where(ServiceAPIKey.school_id.is_(None))
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def count_keys(
        self,
        school_id: int | None = None,
        is_active: bool | None = None,
    ) -> int:
        """
        Count API keys with optional filters.

        Args:
            school_id: Filter by school.
            is_active: Filter by active status.

        Returns:
            Number of matching keys.
        """
        stmt = select(func.count()).select_from(ServiceAPIKey)
        if school_id is not None:
            stmt = stmt.where(ServiceAPIKey.school_id == school_id)
        if is_active is not None:
            stmt = stmt.where(ServiceAPIKey.is_active == is_active)  # noqa: E712
        result = await self.session.execute(stmt)
        return result.scalar_one()


# ======================================================================
# 9. AuditRepository
# ======================================================================


class AuditRepository(BaseRepository[AuditLog]):
    """
    Data-access layer for :class:`AuditLog` and :class:`LoginAttempt`.

    ``audits`` is the audit trail table.  There is NO ``school_id``
    column — scoping is done via JOIN to ``profiles``.

    ``login_attempts`` is **global** (pre-authentication — no school
    context yet).
    """

    model = AuditLog
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Audit Log (partitioned, school-scoped)
    # ------------------------------------------------------------------

    async def log_action(self, log_data: dict[str, Any]) -> AuditLog:
        """
        Log a user action.

        Accepts a dict with legacy field names (``action``, ``created_at``,
        ``school_id``) and remaps them to real column names before INSERT.

        Args:
            log_data: Column values for the audit entry.

        Returns:
            Newly created :class:`AuditLog`.
        """
        # Remap legacy field names to real column names
        data = dict(log_data)
        # Remap legacy key names callers may still pass
        if "action_type" in data and "action" not in data:
            data["action"] = data.pop("action_type")
        if "action_timestamp" in data and "created_at" not in data:
            data["created_at"] = data.pop("action_timestamp")
        # Drop keys that are not columns on AuditLog
        for key in ("request_id_str",):
            data.pop(key, None)
        data.pop("created_at", None)
        if "ip_address" in data and data["ip_address"] is not None:
            from sqlalchemy.dialects.postgresql import INET as _INET
            from sqlalchemy import cast as _cast
            data["ip_address"] = _cast(data["ip_address"], _INET)
        entry = AuditLog(**data)
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_audit_logs(
        self,
        school_id: int,
        limit: int = 100,
        offset: int = 0,
        user_id: UUID | None = None,
        table_name: str | None = None,
        action_type: str | None = None,
        start_date: dt.datetime | None = None,
        end_date: dt.datetime | None = None,
    ) -> list[AuditLog]:
        """
        List audit logs with comprehensive filtering.

        School scoping is achieved by joining to the ``profiles`` table
        (audits no longer carries ``school_id``).

        Args:
            school_id: Tenant isolation key (matched via ``profiles``).
            limit: Maximum rows.
            offset: Rows to skip.
            user_id: Filter to a specific user.
            table_name: Filter to a specific table.
            action_type: Filter by action type (CREATE/UPDATE/DELETE/…).
            start_date: Inclusive lower bound on ``action_timestamp``.
            end_date: Inclusive upper bound on ``action_timestamp``.

        Returns:
            List of :class:`AuditLog` instances.
        """
        stmt = (
            select(AuditLog)
            .join(Profile, AuditLog.user_id == Profile.user_id)
            .where(Profile.school_id == school_id)
            .order_by(AuditLog.created_at.desc())
        )

        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)
        if table_name is not None:
            stmt = stmt.where(AuditLog.table_name == table_name)
        if action_type is not None:
            stmt = stmt.where(AuditLog.action == action_type)
        if start_date is not None:
            stmt = stmt.where(AuditLog.created_at >= start_date)
        if end_date is not None:
            stmt = stmt.where(AuditLog.created_at <= end_date)

        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_audit_logs(
        self,
        school_id: int,
        user_id: UUID | None = None,
        table_name: str | None = None,
        action_type: str | None = None,
        start_date: dt.datetime | None = None,
        end_date: dt.datetime | None = None,
    ) -> int:
        """
        Count audit log entries matching the given filters.

        Args:
            school_id: Tenant isolation key (matched via ``profiles``).
            user_id: Filter to a specific user.
            table_name: Filter to a specific table.
            action_type: Filter by action type.
            start_date: Inclusive lower bound on ``action_timestamp``.
            end_date: Inclusive upper bound on ``action_timestamp``.

        Returns:
            Number of matching audit log entries.
        """
        stmt = (
            select(func.count())
            .select_from(AuditLog)
            .join(Profile, AuditLog.user_id == Profile.user_id)
            .where(Profile.school_id == school_id)
        )
        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)
        if table_name is not None:
            stmt = stmt.where(AuditLog.table_name == table_name)
        if action_type is not None:
            stmt = stmt.where(AuditLog.action == action_type)
        if start_date is not None:
            stmt = stmt.where(AuditLog.created_at >= start_date)
        if end_date is not None:
            stmt = stmt.where(AuditLog.created_at <= end_date)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_record_history(
        self,
        school_id: int,
        table_name: str,
        record_id: str,
    ) -> list[AuditLog]:
        """
        Get the full change history for a specific record.

        Args:
            school_id: Tenant isolation key (matched via ``profiles``).
            table_name: Affected table.
            record_id: Primary key of the record (as string).

        Returns:
            Chronologically ordered list of :class:`AuditLog` entries.
        """
        stmt = (
            select(AuditLog)
            .join(Profile, AuditLog.user_id == Profile.user_id)
            .where(
                Profile.school_id == school_id,
                AuditLog.table_name == table_name,
                AuditLog.record_id == record_id,
            )
            .order_by(AuditLog.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_user_actions(
        self,
        school_id: int,
        user_id: UUID,
        limit: int = 50,
    ) -> list[AuditLog]:
        """
        Get recent actions by a specific user.

        Args:
            school_id: Tenant isolation key (matched via ``profiles``).
            user_id: User whose actions to retrieve.
            limit: Maximum rows.

        Returns:
            List of :class:`AuditLog` instances, newest first.
        """
        stmt = (
            select(AuditLog)
            .join(Profile, AuditLog.user_id == Profile.user_id)
            .where(
                Profile.school_id == school_id,
                AuditLog.user_id == user_id,
            )
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Login Attempt (global — no school_id)
    # ------------------------------------------------------------------

    async def log_login_attempt(
        self, attempt_data: dict[str, Any],
    ) -> LoginAttempt:
        """
        Log a login attempt (successful or failed).

        This is a **global** operation — no ``school_id`` filter because
        login happens before school context is established.

        Args:
            attempt_data: Column values for the attempt record.

        Returns:
            Newly created :class:`LoginAttempt`.
        """
        attempt = LoginAttempt(**attempt_data)
        self.session.add(attempt)
        await self.session.flush()
        return attempt

    async def list_recent_login_attempts(
        self, email: str, hours: int = 24,
        owner_id: UUID | None = None,
    ) -> list[LoginAttempt]:
        """
        Get recent login attempts for an email address.

        Args:
            email: Target email.
            hours: Lookback window in hours.
            owner_id: If provided, filter to only schools created by
                this super_admin (via ``School.created_by``).

        Returns:
            List of :class:`LoginAttempt` instances.
        """
        cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        stmt = (
            select(LoginAttempt)
            .where(
                LoginAttempt.attempt_time >= cutoff,
            )
            .order_by(LoginAttempt.attempt_time.desc())
        )

        if email:
            stmt = stmt.where(LoginAttempt.email == email)

        if owner_id is not None:
            # LoginAttempt is a pre-auth table (no school_id column).
            # Scoping is handled by the email filter provided by the caller.
            # Future: join on a users-to-schools mapping if needed.
            pass

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_failed_attempts(
        self,
        email: str | None = None,
        ip_address: str | None = None,
        minutes: int = 15,
    ) -> int:
        """
        Count recent failed login attempts for brute-force protection.

        Supports independent filtering: provide *email* alone to count
        all failed attempts for that email regardless of IP, or
        *ip_address* alone to count all failed attempts from that IP
        regardless of email.

        Args:
            email: Target email (optional).
            ip_address: Source IP address (optional).
            minutes: Lookback window in minutes.

        Returns:
            Number of failed attempts within the window.
        """
        cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes)
        stmt = (
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.success.is_(False),
                LoginAttempt.attempt_time >= cutoff,
            )
        )
        if email is not None:
            stmt = stmt.where(LoginAttempt.email == email)
        if ip_address is not None:
            stmt = stmt.where(LoginAttempt.ip_address == cast(ip_address, INET))

        result = await self.session.execute(stmt)
        return result.scalar_one()


# ======================================================================
# 10. SettingsRepository
# ======================================================================


class SettingsRepository(BaseRepository[SchoolSetting]):
    """
    Data-access layer for :class:`SchoolSetting`, :class:`UserPreference`,
    and :class:`SchoolConfigCache`.

    ``school_settings`` and ``school_config_cache`` are school-scoped.
    ``user_preferences`` is user-scoped (no ``school_id``).
    """

    model = SchoolSetting
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "setting_key"
    default_order_desc = False

    # ------------------------------------------------------------------
    # School Settings (school-scoped)
    # ------------------------------------------------------------------

    async def get_setting(
        self, school_id: int, setting_key: str,
    ) -> SchoolSetting | None:
        """
        Get a specific school setting by key.

        Args:
            school_id: Tenant isolation key.
            setting_key: Configuration key.

        Returns:
            :class:`SchoolSetting` or ``None``.
        """
        stmt = select(SchoolSetting).where(
            SchoolSetting.school_id == school_id,
            SchoolSetting.setting_key == setting_key,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_settings(self, school_id: int) -> list[SchoolSetting]:
        """
        Get all settings for a school.

        Args:
            school_id: Tenant isolation key.

        Returns:
            List of :class:`SchoolSetting` instances.
        """
        return await self.list(school_id=school_id)

    async def upsert_setting(
        self,
        school_id: int,
        key: str,
        value: Any,
        updated_by: UUID,
    ) -> SchoolSetting:
        """
        Create or update a school setting.

        If a setting with the given key already exists for the school,
        its value is updated.  Otherwise, a new row is created.

        Args:
            school_id: Tenant isolation key.
            key: Configuration key.
            value: Configuration value (stored as JSONB).
            updated_by: User performing the change.

        Returns:
            The upserted :class:`SchoolSetting`.
        """
        stmt = select(SchoolSetting).where(
            SchoolSetting.school_id == school_id,
            SchoolSetting.setting_key == key,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing is not None:
            existing.setting_value = value
            existing.updated_by = updated_by
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        setting = SchoolSetting(
            school_id=school_id,
            setting_key=key,
            setting_value=value,
            updated_by=updated_by,
        )
        self.session.add(setting)
        await self.session.flush()
        await self.session.refresh(setting)
        return setting

    async def delete_setting(self, school_id: int, key: str) -> None:
        """
        Delete a school setting.

        Args:
            school_id: Tenant isolation key.
            key: Configuration key to delete.
        """
        stmt = delete(SchoolSetting).where(
            SchoolSetting.school_id == school_id,
            SchoolSetting.setting_key == key,
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def exists_setting(
        self, school_id: int, setting_key: str,
    ) -> bool:
        """
        Check whether a school setting exists.

        Args:
            school_id: Tenant isolation key.
            setting_key: Configuration key.

        Returns:
            ``True`` if the setting exists.
        """
        return await self.exists_by(
            school_id=school_id, setting_key=setting_key,
        )

    async def count_settings(self, school_id: int) -> int:
        """
        Count settings for a school.

        Args:
            school_id: Tenant isolation key.

        Returns:
            Number of settings.
        """
        return await self.count(school_id=school_id)

    async def bulk_upsert_settings(
        self,
        school_id: int,
        settings: dict[str, Any],
        updated_by: UUID,
    ) -> list[SchoolSetting]:
        """
        Bulk upsert multiple school settings at once.

        Args:
            school_id: Tenant isolation key.
            settings: ``{key: value}`` mapping.
            updated_by: User performing the change.

        Returns:
            List of upserted :class:`SchoolSetting` instances.
        """
        results: list[SchoolSetting] = []
        for key, value in settings.items():
            setting = await self.upsert_setting(
                school_id, key, value, updated_by,
            )
            results.append(setting)
        return results

    # ------------------------------------------------------------------
    # User Preferences (user-scoped — no school_id)
    # ------------------------------------------------------------------

    async def get_preferences(self, user_id: UUID) -> UserPreference | None:
        """
        Get preferences for a user.

        Args:
            user_id: Target user.

        Returns:
            :class:`UserPreference` or ``None``.
        """
        stmt = select(UserPreference).where(
            UserPreference.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_preferences(
        self, user_id: UUID, preferences: dict[str, Any],
    ) -> UserPreference:
        """
        Create or update user preferences.

        If a preference row already exists for the user, its ``preferences``
        JSON is replaced.  Otherwise, a new row is created.

        Args:
            user_id: Target user.
            preferences: Full preferences JSON blob.

        Returns:
            The upserted :class:`UserPreference`.
        """
        stmt = select(UserPreference).where(
            UserPreference.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing is not None:
            existing.preferences = preferences
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        pref = UserPreference(user_id=user_id, preferences=preferences)
        self.session.add(pref)
        await self.session.flush()
        await self.session.refresh(pref)
        return pref

    async def exists_preferences(self, user_id: UUID) -> bool:
        """Check whether preferences exist for a user."""
        stmt = (
            select(func.count())
            .select_from(UserPreference)
            .where(UserPreference.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    # ------------------------------------------------------------------
    # Config Cache (school-scoped)
    # ------------------------------------------------------------------

    async def get_config_cache(
        self, school_id: int,
    ) -> SchoolConfigCache | None:
        """
        Get the cached configuration snapshot for a school.

        Args:
            school_id: Tenant isolation key.

        Returns:
            :class:`SchoolConfigCache` or ``None``.
        """
        stmt = select(SchoolConfigCache).where(
            SchoolConfigCache.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def refresh_config_cache(
        self, school_id: int, config_data: dict[str, Any],
    ) -> SchoolConfigCache:
        """
        Rebuild the school configuration cache.

        If a cache row already exists, it is updated in place.  Otherwise,
        a new row is created.  Generates a version string from the current
        timestamp.

        Args:
            school_id: Tenant isolation key.
            config_data: Full configuration snapshot (must contain
                ``modules``, ``quotas``, and ``billing`` keys).

        Returns:
            The refreshed :class:`SchoolConfigCache`.
        """
        version = dt.datetime.now(dt.timezone.utc).isoformat()

        stmt = select(SchoolConfigCache).where(
            SchoolConfigCache.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing is not None:
            existing.config_json = config_data
            existing.config_version = version
            existing.last_updated = dt.datetime.now(dt.timezone.utc)
            existing.cache_invalidated_at = None
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        cache = SchoolConfigCache(
            school_id=school_id,
            config_json=config_data,
            config_version=version,
        )
        self.session.add(cache)
        await self.session.flush()
        await self.session.refresh(cache)
        return cache

    async def invalidate_cache(self, school_id: int) -> None:
        """
        Mark a school's config cache as invalidated.

        Sets ``cache_invalidated_at`` to the current time.  The cache
        row is not deleted — downstream consumers check this timestamp
        to decide whether to re-read from source tables.

        Args:
            school_id: Tenant isolation key.
        """
        stmt = (
            update(SchoolConfigCache)
            .where(SchoolConfigCache.school_id == school_id)
            .values(cache_invalidated_at=func.now())
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def exists_config_cache(self, school_id: int) -> bool:
        """Check whether a config cache exists for a school."""
        stmt = (
            select(func.count())
            .select_from(SchoolConfigCache)
            .where(SchoolConfigCache.school_id == school_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0
