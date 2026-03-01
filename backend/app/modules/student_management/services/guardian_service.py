"""
Student Guardian Service — Parent/Guardian Management

Handles:
- Add guardian/contact for a student
- Set primary guardian (single-primary enforcement)
- Update guardian details
- Remove guardian safely (sole-guardian protection)
- Custody compliance (non-custodial pickup prevention)
- Portal access linking
- Emergency contact lookup
- Pickup authorization validation

Tenant isolation: student_contacts has no direct school_id column.
All queries join through students.school_id for tenant safety.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
    StudentNotFoundError,
)
from app.modules.core.repositories import AuditRepository
from app.modules.student_management.repositories import (
    StudentContactRepository,
    StudentRepository,
)
from app.modules.student_management.schemas import (
    StudentContactCreate,
    StudentContactResponse,
    StudentContactUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class StudentGuardianService:
    """
    Guardian lifecycle management with custody compliance.

    Responsibilities:
    - CRUD operations on student contacts/guardians
    - Single-primary-guardian enforcement per student
    - Custody-aware pickup authorization validation
    - Sole-guardian deletion protection
    - Portal access management (link/unlink profile_user_id)
    - Emergency contact quick lookup
    - Parent portal student retrieval
    """

    __slots__ = ("session", "student_repo", "contact_repo", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.contact_repo = StudentContactRepository(session)
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # 1. Add Guardian
    # ==================================================================

    async def add_guardian(
        self,
        student_id: int,
        data: StudentContactCreate,
        current_user: dict[str, Any],
    ) -> StudentContactResponse:
        """
        Add a new guardian/contact for a student.

        Business rules:
        - Student must belong to the caller's school.
        - If ``is_primary_contact = True``, all other contacts for this
          student are unset as primary first.
        - Custody compliance: if ``has_custody = False`` and
          ``can_pickup = True``, raise validation error.

        Args:
            student_id: Target student.
            data: Guardian creation payload.
            current_user: Authenticated user context from JWT.

        Returns:
            Newly created contact response.

        Raises:
            StudentNotFoundError: If student not found.
            InvalidDataError: If custody rules are violated.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            # ── Verify student ownership ─────────────────────────────────
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # ── Custody compliance ───────────────────────────────────────
            if data.has_custody is False and data.can_pickup is True:
                raise InvalidDataError(
                    message=(
                        "A contact without legal custody cannot be authorized "
                        "for student pickup. Set can_pickup=False or "
                        "has_custody=True."
                    ),
                    field_errors={
                        "can_pickup": "Non-custodial contacts cannot pickup",
                    },
                )

            # ── Primary contact enforcement ──────────────────────────────
            if data.is_primary_contact:
                await self.contact_repo.unset_primary_for_student(
                    student_id, school_id,
                )

            # ── Create contact ───────────────────────────────────────────
            contact_data = data.model_dump(exclude_none=True)
            contact_data["student_id"] = student_id

            # Convert enum value
            if "relationship_type" in contact_data:
                rel = contact_data["relationship_type"]
                contact_data["relationship_type"] = (
                    rel.value if hasattr(rel, "value") else rel
                )

            contact = await self.contact_repo.create(
                contact_data, resource_type="StudentContact",
            )

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "CREATE",
                "table_name": "student_contacts",
                "record_id": str(contact.id),
                "old_data": None,
                "new_data": {
                    "student_id": student_id,
                    "name": contact.name,
                    "relationship_type": contact.relationship_type,
                    "is_primary_contact": contact.is_primary_contact,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Guardian added: contact_id=%d student_id=%d school_id=%d",
                contact.id, student_id, school_id,
            )

            return StudentContactResponse.model_validate(contact)

        except (StudentNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to add guardian for student_id=%d", student_id,
            )
            raise

    # ==================================================================
    # 2. Set Primary Guardian
    # ==================================================================

    async def set_primary_guardian(
        self,
        student_id: int,
        contact_id: int,
        current_user: dict[str, Any],
        *,
        notes: str | None = None,
    ) -> StudentContactResponse:
        """
        Set a specific contact as the primary guardian.

        Atomically:
        1. Unset is_primary_contact on ALL contacts for this student.
        2. Set is_primary_contact = True on the target contact.

        Args:
            student_id: Target student.
            contact_id: Contact to make primary.
            current_user: Authenticated user context from JWT.
            notes: Optional reason for the change.

        Returns:
            Updated contact response.

        Raises:
            StudentNotFoundError: If student not found.
            ResourceNotFoundError: If contact not found.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            # Verify student
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # Verify contact
            contact = await self.contact_repo.get_by_id_for_student(
                contact_id, student_id, school_id,
            )
            if contact is None:
                raise ResourceNotFoundError(
                    resource_type="StudentContact",
                    resource_id=str(contact_id),
                )

            # ── Atomic primary swap ──────────────────────────────────────
            previous_primary = await self.contact_repo.get_primary_contact(
                student_id, school_id,
            )
            old_primary_id = previous_primary.id if previous_primary else None

            await self.contact_repo.unset_primary_for_student(
                student_id, school_id,
            )

            contact.is_primary_contact = True
            await self.session.flush()
            await self.session.refresh(contact)

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "SET_PRIMARY_GUARDIAN",
                "table_name": "student_contacts",
                "record_id": str(contact_id),
                "old_data": {"previous_primary_contact_id": old_primary_id},
                "new_data": {
                    "new_primary_contact_id": contact_id,
                    "notes": notes,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Primary guardian set: contact_id=%d student_id=%d",
                contact_id, student_id,
            )

            return StudentContactResponse.model_validate(contact)

        except (StudentNotFoundError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to set primary guardian contact_id=%d", contact_id,
            )
            raise

    # ==================================================================
    # 3. Update Guardian
    # ==================================================================

    async def update_guardian(
        self,
        student_id: int,
        contact_id: int,
        data: StudentContactUpdate,
        current_user: dict[str, Any],
    ) -> StudentContactResponse:
        """
        Update an existing guardian's details.

        Business rules:
        - If setting is_primary_contact=True, unset all others first.
        - Custody compliance: cannot set can_pickup=True on non-custodial.
        - Cannot deactivate the sole active guardian.

        Args:
            student_id: Target student.
            contact_id: Contact to update.
            data: Partial update payload.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated contact response.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            contact = await self.contact_repo.get_by_id_for_student(
                contact_id, student_id, school_id,
            )
            if contact is None:
                raise ResourceNotFoundError(
                    resource_type="StudentContact",
                    resource_id=str(contact_id),
                )

            updates = data.model_dump(exclude_none=True)
            if not updates:
                return StudentContactResponse.model_validate(contact)

            # ── Custody compliance ───────────────────────────────────────
            new_custody = updates.get("has_custody", contact.has_custody)
            new_pickup = updates.get("can_pickup", contact.can_pickup)
            if new_custody is False and new_pickup is True:
                raise InvalidDataError(
                    message=(
                        "A contact without legal custody cannot be authorized "
                        "for student pickup."
                    ),
                )

            # ── Sole guardian protection ─────────────────────────────────
            if updates.get("is_active") is False:
                active_count = await self.contact_repo.count_active_contacts(
                    student_id, school_id,
                )
                if active_count <= 1:
                    raise InvalidDataError(
                        message=(
                            "Cannot deactivate the sole active guardian. "
                            "Add another guardian before deactivating this one."
                        ),
                    )

            # ── Primary contact handling ─────────────────────────────────
            if updates.get("is_primary_contact") is True:
                await self.contact_repo.unset_primary_for_student(
                    student_id, school_id,
                )

            # ── Capture old data for audit ───────────────────────────────
            old_data = {k: getattr(contact, k, None) for k in updates}

            # ── Convert enum ─────────────────────────────────────────────
            if "relationship_type" in updates:
                rel = updates["relationship_type"]
                updates["relationship_type"] = (
                    rel.value if hasattr(rel, "value") else rel
                )

            # ── Apply updates ────────────────────────────────────────────
            for key, value in updates.items():
                setattr(contact, key, value)
            await self.session.flush()
            await self.session.refresh(contact)

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "UPDATE",
                "table_name": "student_contacts",
                "record_id": str(contact_id),
                "old_data": _serialize_contact_audit(old_data),
                "new_data": _serialize_contact_audit(updates),
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Guardian updated: contact_id=%d student_id=%d fields=%s",
                contact_id, student_id, list(updates.keys()),
            )

            return StudentContactResponse.model_validate(contact)

        except (StudentNotFoundError, ResourceNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to update guardian contact_id=%d", contact_id,
            )
            raise

    # ==================================================================
    # 4. Remove Guardian (Safe Deletion)
    # ==================================================================

    async def remove_guardian(
        self,
        student_id: int,
        contact_id: int,
        current_user: dict[str, Any],
    ) -> None:
        """
        Deactivate a guardian contact (soft-delete).

        Business rules:
        - Cannot remove the sole active guardian.
        - If removing the primary contact, primary is NOT auto-transferred
          (admin must explicitly set a new primary).

        Args:
            student_id: Target student.
            contact_id: Contact to deactivate.
            current_user: Authenticated user context from JWT.

        Raises:
            StudentNotFoundError: If student not found.
            ResourceNotFoundError: If contact not found.
            InvalidDataError: If this is the sole active guardian.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            contact = await self.contact_repo.get_by_id_for_student(
                contact_id, student_id, school_id,
            )
            if contact is None:
                raise ResourceNotFoundError(
                    resource_type="StudentContact",
                    resource_id=str(contact_id),
                )

            # ── Sole guardian check ──────────────────────────────────────
            active_count = await self.contact_repo.count_active_contacts(
                student_id, school_id,
            )
            if active_count <= 1:
                raise InvalidDataError(
                    message=(
                        "Cannot remove the sole active guardian for this "
                        "student. Every student must have at least one "
                        "active contact."
                    ),
                )

            # ── Deactivate ───────────────────────────────────────────────
            contact.is_active = False
            await self.session.flush()

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "DEACTIVATE",
                "table_name": "student_contacts",
                "record_id": str(contact_id),
                "old_data": {
                    "is_active": True,
                    "name": contact.name,
                },
                "new_data": {"is_active": False},
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Guardian removed: contact_id=%d student_id=%d",
                contact_id, student_id,
            )

        except (StudentNotFoundError, ResourceNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to remove guardian contact_id=%d", contact_id,
            )
            raise

    # ==================================================================
    # 5. List Guardians
    # ==================================================================

    async def list_guardians(
        self,
        student_id: int,
        current_user: dict[str, Any],
        *,
        include_inactive: bool = False,
    ) -> list[StudentContactResponse]:
        """
        List all guardians for a student.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            include_inactive: Include deactivated contacts.

        Returns:
            List of contact responses (primary first).
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        contacts = await self.contact_repo.get_contacts_for_student(
            student_id, school_id, include_inactive=include_inactive,
        )
        return [StudentContactResponse.model_validate(c) for c in contacts]

    # ==================================================================
    # 6. Portal Access Management
    # ==================================================================

    async def link_portal_access(
        self,
        student_id: int,
        contact_id: int,
        profile_user_id: UUID,
        current_user: dict[str, Any],
    ) -> StudentContactResponse:
        """
        Link a guardian contact to a portal login account.

        Sets ``profile_user_id`` on the contact record, enabling the
        parent to log in and view their child's data.

        Args:
            student_id: Target student.
            contact_id: Contact to link.
            profile_user_id: The parent's Supabase auth UUID.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated contact response.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            contact = await self.contact_repo.get_by_id_for_student(
                contact_id, student_id, school_id,
            )
            if contact is None:
                raise ResourceNotFoundError(
                    resource_type="StudentContact",
                    resource_id=str(contact_id),
                )

            old_profile = contact.profile_user_id
            contact.profile_user_id = str(profile_user_id)
            await self.session.flush()
            await self.session.refresh(contact)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "LINK_PORTAL_ACCESS",
                "table_name": "student_contacts",
                "record_id": str(contact_id),
                "old_data": {"profile_user_id": str(old_profile) if old_profile else None},
                "new_data": {"profile_user_id": str(profile_user_id)},
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Portal access linked: contact_id=%d profile=%s",
                contact_id, profile_user_id,
            )

            return StudentContactResponse.model_validate(contact)

        except (StudentNotFoundError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to link portal access contact_id=%d", contact_id,
            )
            raise

    async def unlink_portal_access(
        self,
        student_id: int,
        contact_id: int,
        current_user: dict[str, Any],
    ) -> StudentContactResponse:
        """
        Remove portal login access from a guardian contact.

        Sets ``profile_user_id = None`` on the contact record.

        Args:
            student_id: Target student.
            contact_id: Contact to unlink.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated contact response.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            contact = await self.contact_repo.get_by_id_for_student(
                contact_id, student_id, school_id,
            )
            if contact is None:
                raise ResourceNotFoundError(
                    resource_type="StudentContact",
                    resource_id=str(contact_id),
                )

            old_profile = contact.profile_user_id
            contact.profile_user_id = None
            await self.session.flush()
            await self.session.refresh(contact)

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "UNLINK_PORTAL_ACCESS",
                "table_name": "student_contacts",
                "record_id": str(contact_id),
                "old_data": {"profile_user_id": str(old_profile) if old_profile else None},
                "new_data": {"profile_user_id": None},
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            return StudentContactResponse.model_validate(contact)

        except (StudentNotFoundError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            raise

    # ==================================================================
    # 7. Parent Portal: Get Students for Parent
    # ==================================================================

    async def get_students_for_parent(
        self,
        parent_profile_id: UUID,
        current_user: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """
        Retrieve all students linked to a parent's portal account.

        Used when a parent logs in to see their children.

        Args:
            parent_profile_id: The parent's profiles.user_id.
            current_user: Authenticated user context from JWT.

        Returns:
            List of student summary dicts.
        """
        school_id: int = current_user["school_id"]

        students = await self.contact_repo.get_students_for_parent(
            parent_profile_id, school_id,
        )

        return [
            {
                "student_id": s.student_id,
                "admission_number": s.admission_number,
                "current_class_id": s.current_class_id,
                "academic_status": s.academic_status,
                "is_active": s.is_active,
            }
            for s in students
        ]

    # ==================================================================
    # 8. Emergency Contact Lookup
    # ==================================================================

    async def get_emergency_contacts(
        self,
        student_id: int,
        current_user: dict[str, Any],
    ) -> list[StudentContactResponse]:
        """
        Get all emergency contacts for a student.

        Returns contacts where ``is_emergency_contact = True``.
        Used by the school's safety and emergency response system.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.

        Returns:
            List of emergency contacts.
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        all_contacts = await self.contact_repo.get_active_contacts_for_student(
            student_id, school_id,
        )

        return [
            StudentContactResponse.model_validate(c)
            for c in all_contacts
            if c.is_emergency_contact
        ]

    # ==================================================================
    # 9. Pickup Authorization Validation
    # ==================================================================

    async def validate_pickup_authorization(
        self,
        student_id: int,
        contact_id: int,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Check whether a specific contact is authorized to pick up a student.

        Returns a validation result dict:
        - ``authorized``: bool
        - ``reason``: str (if not authorized)
        - ``contact_name``: str
        - ``relationship``: str
        - ``has_custody``: bool

        Custody compliance: non-custodial contacts are NEVER authorized
        for pickup, regardless of ``can_pickup`` flag.

        Args:
            student_id: Target student.
            contact_id: Contact requesting pickup.
            current_user: Authenticated user context from JWT.

        Returns:
            Pickup authorization result dict.
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        contact = await self.contact_repo.get_by_id_for_student(
            contact_id, student_id, school_id,
        )
        if contact is None:
            raise ResourceNotFoundError(
                resource_type="StudentContact",
                resource_id=str(contact_id),
            )

        authorized = True
        reason = "Authorized for pickup"

        if not contact.is_active:
            authorized = False
            reason = "Contact record is deactivated"
        elif not contact.has_custody:
            authorized = False
            reason = "Contact does not have legal custody"
        elif not contact.can_pickup:
            authorized = False
            reason = "Contact is not authorized for pickup"

        return {
            "authorized": authorized,
            "reason": reason,
            "contact_name": contact.name,
            "relationship": contact.relationship_type,
            "has_custody": contact.has_custody,
            "can_pickup": contact.can_pickup,
            "is_active": contact.is_active,
            "student_id": student_id,
            "contact_id": contact_id,
        }


# ── Module-level helpers ─────────────────────────────────────────────────────

def _serialize_contact_audit(data: dict[str, Any]) -> dict[str, Any]:
    """Serialize contact data for audit logging."""
    result: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, UUID):
            result[key] = str(value)
        elif hasattr(value, "value"):
            result[key] = value.value
        else:
            result[key] = value
    return result
