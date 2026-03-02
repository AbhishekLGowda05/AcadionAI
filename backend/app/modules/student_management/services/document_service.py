"""
Student Document Service — Document Lifecycle Management

Handles:
- Register document metadata (after R2/S3 upload)
- Verify documents (principal/admin stamps verification)
- List documents for a student
- List pending (unverified) documents school-wide
- Document compliance check per student
- Duplicate storage-path prevention

Security model:
- uploaded_by injected from JWT, never from payload
- school_id from JWT, never from payload
- Verification modifies is_verified/verified_by/verified_at
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    DuplicateResourceError,
    ExternalServiceError,
    InvalidDataError,
    ResourceNotFoundError,
    StudentNotFoundError,
)
from app.infrastructure.storage_client import StorageClient
from app.modules.core.repositories import AuditRepository
from app.modules.student_management.repositories import (
    StudentDocumentRepository,
    StudentRepository,
)
from app.modules.student_management.schemas import (
    StudentDocumentCreate,
    StudentDocumentListItem,
    StudentDocumentResponse,
    StudentDocumentVerify,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Required documents for Indian school compliance
_REQUIRED_DOCUMENT_TYPES: frozenset[str] = frozenset({
    "aadhaar",
    "birth_certificate",
    "photo",
})


class StudentDocumentService:
    """
    Document lifecycle from upload-registration through verification.

    Responsibilities:
    - Register document metadata (after client uploads to object storage)
    - Verify documents (admin/principal stamps verification)
    - List documents per student (with optional type filter)
    - Pending verification dashboard (school-wide)
    - Compliance check (which required docs are missing)
    - Storage-path deduplication
    """

    __slots__ = ("session", "student_repo", "doc_repo", "audit_repo", "storage")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.doc_repo = StudentDocumentRepository(session)
        self.audit_repo = AuditRepository(session)
        self.storage = StorageClient()

    # ==================================================================
    # Private: Presigned URL enrichment
    # ==================================================================

    async def _enrich_with_download_url(
        self,
        response: StudentDocumentResponse,
        school_id: int,
    ) -> StudentDocumentResponse:
        """
        Attempt to generate a presigned download URL for the document.

        If the physical file does not exist in R2 (ExternalServiceError
        with reason ``not_found``), sets ``download_url = None`` and
        continues.  Other storage errors also result in ``download_url =
        None`` with a logged warning — a single broken file must not
        crash the entire response.

        Args:
            response: The document response to enrich.
            school_id: Tenant isolation key for R2 path scoping.

        Returns:
            The same response with ``download_url`` populated or ``None``.
        """
        try:
            url = await self.storage.generate_presigned_url(
                response.storage_path, school_id,
            )
            response.download_url = url
        except ExternalServiceError:
            logger.warning(
                "Could not generate presigned URL for doc_id=%d "
                "storage_path=%s school_id=%d — file may not exist in R2",
                response.id, response.storage_path, school_id,
            )
            response.download_url = None
        return response

    # ==================================================================
    # 1. Register Document
    # ==================================================================

    async def register_document(
        self,
        student_id: int,
        data: StudentDocumentCreate,
        current_user: dict[str, Any],
    ) -> StudentDocumentResponse:
        """
        Register document metadata after the file has been uploaded to
        object storage (R2/S3).

        Workflow:
        1. Client uploads the file directly to R2 and obtains a key.
        2. Client calls this service with the storage key + metadata.
        3. Server records metadata with ``uploaded_by`` from JWT.

        Business rules:
        - Student must belong to the caller's school.
        - Duplicate ``storage_path`` within the same school is rejected.
        - ``is_verified`` starts as ``False``.

        Args:
            student_id: Target student.
            data: Document creation payload.
            current_user: Authenticated user context from JWT.

        Returns:
            Newly created document response.

        Raises:
            StudentNotFoundError: If student not found in school.
            DuplicateResourceError: If storage_path already registered.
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

            # ── Storage-path deduplication ───────────────────────────────
            existing = await self.doc_repo.get_by_storage_path(
                data.storage_path, school_id,
            )
            if existing is not None:
                raise DuplicateResourceError(
                    resource_type="StudentDocument",
                    conflicting_field="storage_path",
                )

            # ── Build record ─────────────────────────────────────────────
            doc_data = data.model_dump(exclude_none=True)
            doc_data["student_id"] = student_id
            doc_data["school_id"] = school_id
            doc_data["uploaded_by"] = str(actor_id)
            doc_data["uploaded_at"] = dt.datetime.now(dt.timezone.utc)  # noqa: UP017
            doc_data["is_verified"] = False

            # Convert enum value
            if "document_type" in doc_data:
                dtype = doc_data["document_type"]
                doc_data["document_type"] = (
                    dtype.value if hasattr(dtype, "value") else dtype
                )

            document = await self.doc_repo.create(
                doc_data, resource_type="StudentDocument",
            )

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "CREATE",
                "table_name": "student_documents",
                "record_id": str(document.id),
                "old_data": None,
                "new_data": {
                    "student_id": student_id,
                    "document_type": doc_data.get("document_type"),
                    "document_name": document.document_name,
                    "storage_path": document.storage_path,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Document registered: doc_id=%d type=%s student_id=%d",
                document.id, document.document_type, student_id,
            )

            return StudentDocumentResponse.model_validate(document)

        except (StudentNotFoundError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to register document for student_id=%d", student_id,
            )
            raise

    # ==================================================================
    # 2. Verify Document
    # ==================================================================

    async def verify_document(
        self,
        student_id: int,
        document_id: int,
        data: StudentDocumentVerify,
        current_user: dict[str, Any],
    ) -> StudentDocumentResponse:
        """
        Mark a document as verified by an admin or principal.

        Sets ``is_verified = True``, ``verified_by`` from JWT, and
        ``verified_at`` to current timestamp. Cannot un-verify.

        Args:
            student_id: Target student.
            document_id: Document to verify.
            data: Optional verification notes.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated document response.

        Raises:
            StudentNotFoundError: If student not found.
            ResourceNotFoundError: If document not found.
            InvalidDataError: If document is already verified.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # Fetch document first to check current state
            document = await self.doc_repo.get_by_id_for_student(
                document_id, student_id, school_id,
            )
            if document is None:
                raise ResourceNotFoundError(
                    resource_type="StudentDocument",
                    resource_id=str(document_id),
                )

            if document.is_verified:
                raise InvalidDataError(
                    message=(
                        f"Document {document_id} is already verified by "
                        f"{document.verified_by} at {document.verified_at}. "
                        "Re-verification is not supported."
                    ),
                )

            # ── Mark verified ────────────────────────────────────────────
            verified_doc = await self.doc_repo.mark_verified(
                document_id, student_id, school_id, actor_id,
            )

            # Apply optional notes
            if data.notes:
                verified_doc.notes = data.notes
                await self.session.flush()

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "VERIFY_DOCUMENT",
                "table_name": "student_documents",
                "record_id": str(document_id),
                "old_data": {"is_verified": False},
                "new_data": {
                    "is_verified": True,
                    "verified_by": str(actor_id),
                    "notes": data.notes,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Document verified: doc_id=%d by=%s student_id=%d",
                document_id, actor_id, student_id,
            )

            return StudentDocumentResponse.model_validate(verified_doc)

        except (StudentNotFoundError, ResourceNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to verify document_id=%d", document_id,
            )
            raise

    # ==================================================================
    # 3. List Documents for Student
    # ==================================================================

    async def list_documents(
        self,
        student_id: int,
        current_user: dict[str, Any],
        *,
        document_type: str | None = None,
    ) -> list[StudentDocumentResponse]:
        """
        List all documents for a student, optionally filtered by type.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            document_type: Optional filter (e.g. 'aadhaar').

        Returns:
            List of document responses (newest first).
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        documents = await self.doc_repo.list_by_student(
            student_id, school_id, document_type=document_type,
        )

        results: list[StudentDocumentResponse] = []
        for doc in documents:
            response = StudentDocumentResponse.model_validate(doc)
            await self._enrich_with_download_url(response, school_id)
            results.append(response)

        return results

    # ==================================================================
    # 4. Get Single Document
    # ==================================================================

    async def get_document(
        self,
        student_id: int,
        document_id: int,
        current_user: dict[str, Any],
    ) -> StudentDocumentResponse:
        """
        Fetch a specific document with full ownership verification.

        Args:
            student_id: Target student.
            document_id: Document PK.
            current_user: Authenticated user context from JWT.

        Returns:
            Document response.

        Raises:
            StudentNotFoundError: If student not found.
            ResourceNotFoundError: If document not found.
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        document = await self.doc_repo.get_by_id_for_student(
            document_id, student_id, school_id,
        )
        if document is None:
            raise ResourceNotFoundError(
                resource_type="StudentDocument",
                resource_id=str(document_id),
            )

        response = StudentDocumentResponse.model_validate(document)
        await self._enrich_with_download_url(response, school_id)
        return response

    # ==================================================================
    # 5. Pending Verification Dashboard
    # ==================================================================

    async def list_pending_verification(
        self,
        current_user: dict[str, Any],
        *,
        student_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentDocumentListItem]:
        """
        List all unverified documents across the school.

        Powers the admin document-verification dashboard. Optionally
        narrows results to a single student.

        Args:
            current_user: Authenticated user context from JWT.
            student_id: Optional filter to one student.
            offset: Pagination offset.
            limit: Maximum rows.

        Returns:
            List of compact document list items.
        """
        school_id: int = current_user["school_id"]

        documents = await self.doc_repo.list_unverified_documents(
            school_id,
            student_id=student_id,
            offset=offset,
            limit=limit,
        )

        return [
            StudentDocumentListItem.model_validate(doc)
            for doc in documents
        ]

    # ==================================================================
    # 6. Document Compliance Check
    # ==================================================================

    async def check_compliance(
        self,
        student_id: int,
        current_user: dict[str, Any],
        *,
        required_types: frozenset[str] | None = None,
    ) -> dict[str, Any]:
        """
        Check which required document types a student has uploaded and
        which are still missing.

        Used for the enrollment completion checklist and compliance
        reporting.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            required_types: Override the default required document types.
                Defaults to ``_REQUIRED_DOCUMENT_TYPES``.

        Returns:
            Compliance result dict:
            - ``student_id``: int
            - ``is_compliant``: bool (all required types present)
            - ``total_documents``: int
            - ``verified_count``: int
            - ``unverified_count``: int
            - ``required_types``: list of required types
            - ``uploaded_types``: list of types that have been uploaded
            - ``missing_types``: list of types that are still required
            - ``type_counts``: dict of type → count
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        if required_types is None:
            required_types = _REQUIRED_DOCUMENT_TYPES

        # Get all documents for the student
        documents = await self.doc_repo.list_by_student(
            student_id, school_id,
        )

        # Aggregate
        type_counts = await self.doc_repo.count_by_document_type(
            student_id, school_id,
        )
        uploaded_types = set(type_counts.keys())
        missing_types = required_types - uploaded_types

        verified_count = sum(1 for d in documents if d.is_verified)
        unverified_count = len(documents) - verified_count

        return {
            "student_id": student_id,
            "is_compliant": len(missing_types) == 0,
            "total_documents": len(documents),
            "verified_count": verified_count,
            "unverified_count": unverified_count,
            "required_types": sorted(required_types),
            "uploaded_types": sorted(uploaded_types),
            "missing_types": sorted(missing_types),
            "type_counts": type_counts,
        }
