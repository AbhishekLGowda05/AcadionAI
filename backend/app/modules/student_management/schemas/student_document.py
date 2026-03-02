"""
StudentDocument Schemas — API Contracts for Student Document Metadata

Schema inventory:
    Request-facing (client → server):
        - ``StudentDocumentCreate`` — POST /students/{id}/documents
        - ``StudentDocumentVerify`` — PATCH /students/{id}/documents/{doc_id}/verify

    Response-facing (server → client):
        - ``StudentDocumentResponse``  — full metadata response
        - ``StudentDocumentListItem``  — compact row for the document tab list

Security note
-------------
The following fields are **system-owned** and never accepted from clients:
- ``uploaded_by``       — always the JWT identity of the caller
- ``school_id``         — always injected from the verified JWT
- ``is_verified``       — starts False; set only by the verify endpoint
- ``verified_by``       — set from the JWT at verification time
- ``verified_at``       — server-set timestamp
- ``is_encrypted``      — infrastructure concern, set by the storage layer
- ``encryption_key_id`` — internal encryption key reference, never exposed
- ``uploaded_at``       — server-set timestamp
- ``student_id``        — comes from the URL path

Storage convention
------------------
``storage_path`` is the raw object-storage key, following the convention:
``school-{school_id}/students/{student_id}/docs/{document_type}/{filename}``
The client is expected to upload the file to R2 first, then register the
metadata here with the resulting path.
"""

from __future__ import annotations

import datetime as dt  # noqa: TCH003
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# Enums
# ======================================================================

class DocumentType(str, Enum):  # noqa: UP042
    """
    Maps byte-for-byte to the ``document_type`` CHECK constraint on
    ``student_documents``. Values are lowercase with underscores exactly
    as the database stores them.
    """

    aadhaar = "aadhaar"
    birth_certificate = "birth_certificate"
    transfer_certificate = "transfer_certificate"
    marksheet = "marksheet"
    photo = "photo"
    medical_certificate = "medical_certificate"
    income_certificate = "income_certificate"
    caste_certificate = "caste_certificate"
    residence_proof = "residence_proof"
    other = "other"


# ======================================================================
# Create
# ======================================================================

class StudentDocumentCreate(BaseModel):
    """
    Payload for registering document metadata after the file has been
    uploaded to object storage (R2/S3).

    Workflow:
    1. Client uploads the file directly to R2 and obtains the storage key.
    2. Client calls POST /students/{id}/documents with this schema.
    3. The server records metadata; ``uploaded_by`` is set from the JWT.

    ``student_id`` comes from the URL path — never include it in the body.
    """

    model_config = ConfigDict(extra="forbid")

    # Required document metadata
    storage_path: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description=(
            "Object-storage key / path returned after uploading to R2. "
            "Convention: school-{school_id}/students/{student_id}/docs/{type}/{filename}"
        ),
    )
    document_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Original filename for display purposes, e.g. 'aadhaar_front.jpg'",
    )
    document_type: DocumentType = Field(
        ...,
        description=(
            "Type of document. Allowed values: aadhaar, birth_certificate, "
            "transfer_certificate, marksheet, photo, medical_certificate, "
            "income_certificate, caste_certificate, residence_proof, other."
        ),
    )

    # Optional metadata
    file_size_bytes: int | None = Field(
        default=None,
        ge=0,
        description="File size in bytes. Used for storage quota tracking.",
    )
    mime_type: str | None = Field(
        default=None,
        max_length=100,
        description="MIME type of the uploaded file, e.g. 'image/jpeg', 'application/pdf'.",
    )
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional admin notes about this document.",
    )


# ======================================================================
# Verify (dedicated endpoint schema)
# ======================================================================

class StudentDocumentVerify(BaseModel):
    """
    Payload for PATCH /students/{id}/documents/{doc_id}/verify.

    The verification action is entirely determined by the URL and the
    caller's JWT identity:
    - ``is_verified`` is set to ``True`` by the server.
    - ``verified_by`` is set from the JWT ``user_id``.
    - ``verified_at`` is set to the current server timestamp.

    An optional ``notes`` field allows the verifier to record an observation.
    """

    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(
        default=None,
        max_length=1000,
        description=(
            "Optional notes from the staff member who verified the document, "
            "e.g. 'Aadhaar matches parent's copy shown at counter'."
        ),
    )


# ======================================================================
# Response
# ======================================================================

class StudentDocumentResponse(BaseModel):
    """
    Full metadata response for a student document.

    ``encryption_key_id`` is an internal infrastructure concern and is
    intentionally excluded. ``is_encrypted`` is included so the client
    can understand how to handle the file retrieval.

    ``storage_path`` is the raw object-storage key. The API layer is
    responsible for generating pre-signed download URLs before returning
    this response if that convention is adopted.
    """

    model_config = ConfigDict(from_attributes=True)

    # PKs & tenant fields
    id: int
    student_id: int = Field(description="FK → students.student_id")
    school_id: int = Field(description="FK → schools.school_id — tenant isolation key")

    # Document metadata
    document_type: DocumentType = Field(description="Type of document")
    document_name: str = Field(description="Original filename for display")
    storage_path: str = Field(
        description=(
            "Object-storage key. Convention: "
            "school-{school_id}/students/{student_id}/docs/{type}/{filename}"
        ),
    )
    file_size_bytes: int | None = Field(
        default=None,
        description="File size in bytes",
    )
    mime_type: str | None = None

    # Verification (system-managed, read-only)
    is_verified: bool | None = Field(
        default=None,
        description="Whether the document has been verified against the original by staff",
    )
    verified_by: str | None = Field(
        default=None,
        description="UUID of the staff member who verified the document",
    )
    verified_at: dt.datetime | None = Field(
        default=None,
        description="Timestamp when the document was verified",
    )

    # Encryption (infrastructure — key ID excluded, flag included)
    is_encrypted: bool | None = Field(
        default=None,
        description="Whether the file is encrypted at rest in object storage",
    )

    # Upload tracking (system-managed, read-only)
    uploaded_by: str = Field(
        description="UUID of the staff/admin who uploaded the document",
    )
    uploaded_at: dt.datetime | None = Field(
        default=None,
        description="Timestamp when the document was uploaded",
    )

    notes: str | None = None

    # Download URL (populated at response time by the service layer)
    download_url: str | None = Field(
        default=None,
        description=(
            "Presigned download URL for the file in object storage. "
            "``null`` if the physical file is not currently available in R2."
        ),
    )


# ======================================================================
# List item (compact — for the document tab)
# ======================================================================

class StudentDocumentListItem(BaseModel):
    """
    Compact document row for the student documents tab list.

    Omits ``notes``, ``storage_path``, and encryption fields — these are
    only needed in the full detail view or download flow.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    document_type: DocumentType = Field(description="Type of document")
    document_name: str = Field(description="Original filename for display")
    is_verified: bool | None = Field(
        default=None,
        description="Whether the document has been verified by staff",
    )
    uploaded_at: dt.datetime | None = Field(
        default=None,
        description="When the document was uploaded",
    )
    file_size_bytes: int | None = Field(
        default=None,
        description="File size in bytes — useful for display in the document list",
    )
    mime_type: str | None = None
