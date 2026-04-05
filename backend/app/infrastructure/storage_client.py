"""
Cloudflare R2 Storage Client — Multi-Tenant File Management

S3-compatible async wrapper around boto3 for Cloudflare R2.

Provides:
    - ``upload_file``       — Upload with size/type validation + school isolation
    - ``download_file``     — Download with school ownership verification
    - ``delete_file``       — Admin-only deletion with audit logging
    - ``list_files``        — List objects scoped to a school prefix
    - ``generate_presigned_url`` — Temporary signed URL for frontend downloads
    - ``get_file_metadata`` — Head-object for size, content-type, last-modified

Bucket organisation (all paths auto-prefixed with ``school-{school_id}/``):
    student-photos/{student_id}.jpg
    documents/{document_type}/{filename}
    exports/{export_type}/{timestamp}.csv
    invoices/{year}/{month}/{invoice_id}.pdf
    certificates/{student_id}/{cert_type}.pdf

Security:
    - **Multi-tenancy enforced**: Every operation validates ``school_id`` against the
      key prefix — cross-school access is impossible at the infrastructure level.
    - **Presigned URLs**: Frontend never receives R2 credentials.
    - **Admin-only deletion**: Prevents accidental data loss.
    - **File validation**: Size and MIME type checked before upload.

Usage::

    from app.infrastructure.storage_client import StorageClient

    storage = StorageClient()
    url = await storage.upload_file(
        file_data=photo_bytes,
        file_path="student-photos/42.jpg",
        content_type="image/jpeg",
        school_id=1,
    )
"""

from __future__ import annotations

import asyncio
import io
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.core.config import settings
from app.core.constants import (
    ALLOWED_MIME_TYPES,
    MAX_FILE_SIZE_MB,
)
from app.core.exceptions import (
    AuthorizationError,
    ExternalServiceError,
    InvalidDataError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class StorageClient:
    """
    Async-compatible wrapper around boto3 for Cloudflare R2 (S3-compatible).

    All file paths are automatically prefixed with ``school-{school_id}/`` to
    enforce multi-tenant isolation at the storage level.

    Note:
        boto3 is synchronous. All calls are offloaded via ``asyncio.to_thread``
        to avoid blocking the event loop.
    """

    def __init__(self) -> None:
        """
        Initialise the S3 client targeting the Cloudflare R2 endpoint.

        Reads credentials from ``app.core.config.settings``.
        """
        self._bucket = settings.R2_BUCKET_NAME
        self._public_url = settings.R2_PUBLIC_URL
        self._client: boto3.client | None = None

    def _get_client(self) -> Any:
        """Lazy-initialise the boto3 S3 client (connection pooled internally)."""
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=settings.r2_endpoint,
                aws_access_key_id=settings.R2_ACCESS_KEY_ID,
                aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
                region_name="auto",
                config=BotoConfig(
                    retries={"max_attempts": 3, "mode": "adaptive"},
                    connect_timeout=10,
                    read_timeout=30,
                    signature_version="s3v4",
                ),
            )
        return self._client

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _school_prefix(school_id: int) -> str:
        """Return the tenant-scoped key prefix."""
        return f"school-{school_id}/"

    @staticmethod
    def _full_key(school_id: int, file_path: str) -> str:
        """Build the full object key with school prefix."""
        # Strip leading slashes to prevent double-prefix
        clean_path = file_path.lstrip("/")
        return f"school-{school_id}/{clean_path}"

    @staticmethod
    def _validate_school_ownership(full_key: str, school_id: int) -> None:
        """
        Ensure the object key belongs to the specified school.

        Raises:
            AuthorizationError: If the key prefix doesn't match.
        """
        expected_prefix = f"school-{school_id}/"
        if not full_key.startswith(expected_prefix):
            logger.warning(
                "Cross-school access attempt: key=%s expected_prefix=%s",
                full_key,
                expected_prefix,
            )
            raise AuthorizationError(
                message="You do not have permission to access this file",
                error_code="STORAGE_CROSS_SCHOOL_ACCESS",
                details={"key": full_key, "school_id": school_id},
            )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_file(
        file_data: bytes,
        content_type: str,
        max_size_mb: int = MAX_FILE_SIZE_MB,
    ) -> None:
        """
        Validate file size and MIME type before upload.

        Args:
            file_data: Raw file bytes.
            content_type: MIME type string.
            max_size_mb: Maximum allowed size in megabytes.

        Raises:
            InvalidDataError: If size or type validation fails.
        """
        size_mb = len(file_data) / (1024 * 1024)
        if size_mb > max_size_mb:
            raise InvalidDataError(
                message=f"File too large: {size_mb:.1f}MB exceeds {max_size_mb}MB limit",
                field_errors={"file": f"Maximum size is {max_size_mb}MB"},
            )

        if content_type not in ALLOWED_MIME_TYPES:
            raise InvalidDataError(
                message=f"Unsupported file type: {content_type}",
                field_errors={"content_type": f"Allowed types: {', '.join(sorted(ALLOWED_MIME_TYPES))}"},
            )

    # ------------------------------------------------------------------
    # CRUD Operations
    # ------------------------------------------------------------------

    async def upload_file(
        self,
        file_data: bytes,
        file_path: str,
        content_type: str,
        school_id: int,
        max_size_mb: int = MAX_FILE_SIZE_MB,
    ) -> str:
        """
        Upload a file to R2 with validation and school isolation.

        Args:
            file_data: Raw file bytes.
            file_path: Relative path within the school prefix
                (e.g. ``"student-photos/42.jpg"``).
            content_type: MIME type (e.g. ``"image/jpeg"``).
            school_id: Owning school's ID (from JWT, never user input).
            max_size_mb: Override max file size.

        Returns:
            The full object key (e.g. ``"school-5/student-photos/42.jpg"``).
            If ``R2_PUBLIC_URL`` is set, returns the full public URL instead.

        Raises:
            InvalidDataError: File too large or unsupported type.
            ExternalServiceError: R2 upload failed.
        """
        self._validate_file(file_data, content_type, max_size_mb)
        full_key = self._full_key(school_id, file_path)

        try:
            client = self._get_client()
            await asyncio.to_thread(
                lambda: client.put_object(
                    Bucket=self._bucket,
                    Key=full_key,
                    Body=io.BytesIO(file_data),
                    ContentType=content_type,
                    ContentLength=len(file_data),
                )
            )
            logger.info(
                "File uploaded: key=%s size=%d content_type=%s school_id=%d",
                full_key,
                len(file_data),
                content_type,
                school_id,
            )

            if self._public_url:
                return f"{self._public_url.rstrip('/')}/{full_key}"
            return full_key

        except ClientError as exc:
            logger.error(
                "R2 upload failed: key=%s error=%s school_id=%d",
                full_key,
                exc,
                school_id,
            )
            raise ExternalServiceError(
                service_name="Cloudflare R2",
                details={"operation": "upload", "key": full_key},
            ) from exc

    async def download_file(self, file_path: str, school_id: int) -> bytes:
        """
        Download a file from R2.

        Args:
            file_path: Relative path within the school prefix.
            school_id: Owning school's ID.

        Returns:
            Raw file bytes.

        Raises:
            AuthorizationError: Cross-school access attempt.
            ExternalServiceError: R2 download failed or file not found.
        """
        full_key = self._full_key(school_id, file_path)
        self._validate_school_ownership(full_key, school_id)

        try:
            client = self._get_client()
            response = await asyncio.to_thread(
                lambda: client.get_object(Bucket=self._bucket, Key=full_key)
            )
            data: bytes = await asyncio.to_thread(response["Body"].read)
            logger.info(
                "File downloaded: key=%s size=%d school_id=%d",
                full_key,
                len(data),
                school_id,
            )
            return data

        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "Unknown")
            if error_code in ("NoSuchKey", "404"):
                logger.warning(
                    "File not found: key=%s school_id=%d",
                    full_key,
                    school_id,
                )
                raise ExternalServiceError(
                    service_name="Cloudflare R2",
                    details={"operation": "download", "key": full_key, "reason": "not_found"},
                ) from exc
            logger.error(
                "R2 download failed: key=%s error=%s school_id=%d",
                full_key,
                exc,
                school_id,
            )
            raise ExternalServiceError(
                service_name="Cloudflare R2",
                details={"operation": "download", "key": full_key},
            ) from exc

    async def delete_file(
        self,
        file_path: str,
        school_id: int,
        user_role: str,
    ) -> bool:
        """
        Delete a file from R2 (admin-only).

        Args:
            file_path: Relative path within the school prefix.
            school_id: Owning school's ID.
            user_role: Role of the requesting user (must be ``"admin"``).

        Returns:
            ``True`` on successful deletion.

        Raises:
            AuthorizationError: User is not an admin.
            ExternalServiceError: R2 delete failed.
        """
        if user_role != "admin":
            logger.warning(
                "Non-admin delete attempt: role=%s file=%s school_id=%d",
                user_role,
                file_path,
                school_id,
            )
            raise AuthorizationError(
                message="Only admins can delete files",
                error_code="ADMIN_REQUIRED_FOR_DELETE",
            )

        full_key = self._full_key(school_id, file_path)
        self._validate_school_ownership(full_key, school_id)

        try:
            client = self._get_client()
            await asyncio.to_thread(
                lambda: client.delete_object(Bucket=self._bucket, Key=full_key)
            )
            logger.info(
                "File deleted: key=%s school_id=%d role=%s",
                full_key,
                school_id,
                user_role,
            )
            return True

        except ClientError as exc:
            logger.error(
                "R2 delete failed: key=%s error=%s school_id=%d",
                full_key,
                exc,
                school_id,
            )
            raise ExternalServiceError(
                service_name="Cloudflare R2",
                details={"operation": "delete", "key": full_key},
            ) from exc

    async def list_files(
        self,
        prefix: str,
        school_id: int,
        max_results: int = 100,
    ) -> list[str]:
        """
        List files under a school-scoped prefix.

        Args:
            prefix: Sub-prefix within the school folder
                (e.g. ``"student-photos/"``).
            school_id: Owning school's ID.
            max_results: Maximum number of keys to return.

        Returns:
            List of full object keys.
        """
        school_prefix = self._school_prefix(school_id)
        full_prefix = f"{school_prefix}{prefix.lstrip('/')}"

        try:
            client = self._get_client()
            response = await asyncio.to_thread(
                lambda: client.list_objects_v2(
                    Bucket=self._bucket,
                    Prefix=full_prefix,
                    MaxKeys=max_results,
                )
            )
            keys = [obj["Key"] for obj in response.get("Contents", [])]
            logger.debug(
                "Listed %d files: prefix=%s school_id=%d",
                len(keys),
                full_prefix,
                school_id,
            )
            return keys

        except ClientError as exc:
            logger.error(
                "R2 list failed: prefix=%s error=%s school_id=%d",
                full_prefix,
                exc,
                school_id,
            )
            raise ExternalServiceError(
                service_name="Cloudflare R2",
                details={"operation": "list", "prefix": full_prefix},
            ) from exc

    async def generate_presigned_url(
        self,
        file_path: str,
        school_id: int,
        expiration: int = 3600,
    ) -> str:
        """
        Generate a temporary signed URL for file download.

        The URL is valid for ``expiration`` seconds (default 1 hour). The frontend
        uses this to serve files without ever receiving R2 credentials.

        Args:
            file_path: Relative path within the school prefix.
            school_id: Owning school's ID.
            expiration: URL validity in seconds.

        Returns:
            Presigned URL string.

        Raises:
            AuthorizationError: Cross-school access attempt.
            ExternalServiceError: URL generation failed.
        """
        full_key = self._full_key(school_id, file_path)
        self._validate_school_ownership(full_key, school_id)

        try:
            client = self._get_client()
            url: str = await asyncio.to_thread(
                lambda: client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self._bucket, "Key": full_key},
                    ExpiresIn=expiration,
                )
            )
            logger.debug(
                "Presigned URL generated: key=%s expiration=%ds school_id=%d",
                full_key,
                expiration,
                school_id,
            )
            return url

        except ClientError as exc:
            logger.error(
                "R2 presigned URL failed: key=%s error=%s school_id=%d",
                full_key,
                exc,
                school_id,
            )
            raise ExternalServiceError(
                service_name="Cloudflare R2",
                details={"operation": "presign", "key": full_key},
            ) from exc

    async def get_file_metadata(
        self,
        file_path: str,
        school_id: int,
    ) -> dict[str, Any]:
        """
        Retrieve file metadata without downloading the file body.

        Args:
            file_path: Relative path within the school prefix.
            school_id: Owning school's ID.

        Returns:
            Dict with ``size``, ``content_type``, ``last_modified``, ``etag``.

        Raises:
            AuthorizationError: Cross-school access attempt.
            ExternalServiceError: Head-object failed or file not found.
        """
        full_key = self._full_key(school_id, file_path)
        self._validate_school_ownership(full_key, school_id)

        try:
            client = self._get_client()
            head = await asyncio.to_thread(
                lambda: client.head_object(Bucket=self._bucket, Key=full_key)
            )
            metadata: dict[str, Any] = {
                "size": head.get("ContentLength", 0),
                "content_type": head.get("ContentType", "application/octet-stream"),
                "last_modified": head.get("LastModified", "").isoformat()
                if head.get("LastModified")
                else None,
                "etag": head.get("ETag", "").strip('"'),
            }
            logger.debug(
                "File metadata retrieved: key=%s size=%d school_id=%d",
                full_key,
                metadata["size"],
                school_id,
            )
            return metadata

        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "Unknown")
            if error_code in ("404", "NoSuchKey"):
                logger.warning("File not found (head): key=%s school_id=%d", full_key, school_id)
                raise ExternalServiceError(
                    service_name="Cloudflare R2",
                    details={"operation": "head", "key": full_key, "reason": "not_found"},
                ) from exc
            logger.error(
                "R2 head failed: key=%s error=%s school_id=%d",
                full_key,
                exc,
                school_id,
            )
            raise ExternalServiceError(
                service_name="Cloudflare R2",
                details={"operation": "head", "key": full_key},
            ) from exc


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

_storage_client_instance: StorageClient | None = None


def get_storage_client() -> StorageClient:
    """
    FastAPI dependency that returns a singleton ``StorageClient`` instance.

    Usage::

        @router.get("/files/{key}")
        async def get_file(
            storage: Annotated[StorageClient, Depends(get_storage_client)],
        ):
            data = await storage.download_file(key, school_id=...)
    """
    global _storage_client_instance
    if _storage_client_instance is None:
        _storage_client_instance = StorageClient()
    return _storage_client_instance
