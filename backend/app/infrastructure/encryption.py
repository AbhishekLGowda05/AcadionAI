"""
Encryption Service — Fernet Symmetric Encryption for PII at Rest

Provides:
    - ``encrypt`` / ``decrypt``       — String-level encryption
    - ``encrypt_dict`` / ``decrypt_dict`` — JSON dict encryption
    - ``encrypt_aadhaar`` / ``decrypt_aadhaar`` — Aadhaar-specific (audit-logged)
    - ``encrypt_payment_key`` / ``decrypt_payment_key`` — Payment secrets
    - ``rotate_key``                 — Re-encrypt data with a new key

Uses Fernet (AES-128-CBC + HMAC-SHA256) from the ``cryptography`` library.

Encrypted fields in the database:
    - ``schools.razorpay_key_id`` / ``schools.razorpay_key_secret``
    - ``profiles.aadhaar_number``
    - ``service_api_keys.encrypted_key``

Key management:
    - Encryption key loaded from ``ENCRYPTION_KEY`` environment variable.
    - Key rotation every 90 days (see ``workers/key_rotation.py``).
    - Decrypted values are NEVER logged — only metadata is emitted.

Legal compliance:
    - **India**: Aadhaar numbers MUST be encrypted at rest (UIDAI mandate).
    - **PCI-DSS**: Payment gateway secrets must be encrypted.

Usage::

    from app.infrastructure.encryption import EncryptionService

    enc = EncryptionService()
    cipher = enc.encrypt_aadhaar("123456789012")
    plain  = enc.decrypt_aadhaar(cipher)  # audit log emitted automatically
"""

from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.exceptions import EncryptionError
from app.core.logging import get_logger

logger = get_logger(__name__)


class EncryptionService:
    """
    Fernet-based symmetric encryption service.

    Each instance holds a single ``Fernet`` cipher initialised from the
    application's ``ENCRYPTION_KEY``.  All methods are synchronous because
    Fernet operations are CPU-bound and fast (< 1 ms for typical payloads).

    Thread-safety: ``Fernet`` is stateless after construction — safe to share
    across async tasks / threads.
    """

    def __init__(self, key: str | None = None) -> None:
        """
        Initialise the Fernet cipher.

        Args:
            key: Optional override (used during key rotation).  Defaults to
                ``settings.ENCRYPTION_KEY``.

        Raises:
            EncryptionError: If the key is invalid or missing.
        """
        raw_key = key or settings.ENCRYPTION_KEY
        if not raw_key:
            raise EncryptionError(
                details={"reason": "ENCRYPTION_KEY is not configured"},
            )
        try:
            self._fernet = Fernet(raw_key.encode() if isinstance(raw_key, str) else raw_key)
        except (ValueError, TypeError) as exc:
            raise EncryptionError(
                details={"reason": f"Invalid ENCRYPTION_KEY format: {exc}"},
            ) from exc

    # ------------------------------------------------------------------
    # Core encrypt / decrypt
    # ------------------------------------------------------------------

    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt a plain-text string using Fernet.

        Args:
            plaintext: The raw string to encrypt.

        Returns:
            URL-safe base64-encoded cipher-text string.

        Raises:
            EncryptionError: If encryption fails.
        """
        if not plaintext:
            raise EncryptionError(details={"reason": "Cannot encrypt empty string"})
        try:
            token = self._fernet.encrypt(plaintext.encode("utf-8"))
            return token.decode("utf-8")
        except Exception as exc:
            logger.error("Encryption failed: %s", type(exc).__name__)
            raise EncryptionError(details={"reason": "Encryption operation failed"}) from exc

    def decrypt(self, ciphertext: str) -> str:
        """
        Decrypt a Fernet-encrypted string.

        Args:
            ciphertext: The encrypted string from :meth:`encrypt`.

        Returns:
            Original plain-text string.

        Raises:
            EncryptionError: If the key is wrong, data is tampered, or token expired.
        """
        if not ciphertext:
            raise EncryptionError(details={"reason": "Cannot decrypt empty ciphertext"})
        try:
            plaintext = self._fernet.decrypt(ciphertext.encode("utf-8"))
            return plaintext.decode("utf-8")
        except InvalidToken as exc:
            logger.error("Decryption failed — invalid token or wrong key")
            raise EncryptionError(
                details={"reason": "Decryption failed — invalid token or wrong key"},
            ) from exc
        except Exception as exc:
            logger.error("Decryption failed: %s", type(exc).__name__)
            raise EncryptionError(details={"reason": "Decryption operation failed"}) from exc

    # ------------------------------------------------------------------
    # Dict encrypt / decrypt (for complex PII objects)
    # ------------------------------------------------------------------

    def encrypt_dict(self, data: dict[str, Any]) -> str:
        """
        Serialise a dict to JSON and encrypt it.

        Args:
            data: Dictionary to encrypt (must be JSON-serialisable).

        Returns:
            Encrypted string.

        Raises:
            EncryptionError: If serialisation or encryption fails.
        """
        try:
            json_str = json.dumps(data, default=str, ensure_ascii=False)
            return self.encrypt(json_str)
        except EncryptionError:
            raise
        except Exception as exc:
            logger.error("Dict encryption failed: %s", type(exc).__name__)
            raise EncryptionError(
                details={"reason": "Failed to serialise dict for encryption"},
            ) from exc

    def decrypt_dict(self, ciphertext: str) -> dict[str, Any]:
        """
        Decrypt and deserialise a JSON dict.

        Args:
            ciphertext: Encrypted string from :meth:`encrypt_dict`.

        Returns:
            Original dictionary.

        Raises:
            EncryptionError: If decryption or JSON parsing fails.
        """
        try:
            json_str = self.decrypt(ciphertext)
            return json.loads(json_str)
        except EncryptionError:
            raise
        except json.JSONDecodeError as exc:
            logger.error("Decrypted data is not valid JSON")
            raise EncryptionError(
                details={"reason": "Decrypted data is not valid JSON"},
            ) from exc

    # ------------------------------------------------------------------
    # Key rotation
    # ------------------------------------------------------------------

    @staticmethod
    def rotate_key(old_key: str, new_key: str, ciphertext: str) -> str:
        """
        Re-encrypt data with a new key.

        Steps:
            1. Decrypt with the old key.
            2. Encrypt with the new key.

        Args:
            old_key: The current (outgoing) Fernet key.
            new_key: The replacement Fernet key.
            ciphertext: Data encrypted under ``old_key``.

        Returns:
            Data re-encrypted under ``new_key``.

        Raises:
            EncryptionError: If either key is invalid or the ciphertext can't be
                decrypted with the old key.
        """
        try:
            old_service = EncryptionService(key=old_key)
            new_service = EncryptionService(key=new_key)
            plaintext = old_service.decrypt(ciphertext)
            rotated = new_service.encrypt(plaintext)
            logger.info("Key rotation completed for one record")
            return rotated
        except EncryptionError:
            raise
        except Exception as exc:
            logger.error("Key rotation failed: %s", type(exc).__name__)
            raise EncryptionError(
                details={"reason": "Key rotation failed"},
            ) from exc

    # ------------------------------------------------------------------
    # Domain-specific convenience methods (Aadhaar, Payment keys)
    # ------------------------------------------------------------------

    def encrypt_aadhaar(self, aadhaar: str) -> str:
        """
        Encrypt an Aadhaar number.

        Validates 12-digit format before encrypting.

        Args:
            aadhaar: 12-digit Aadhaar number.

        Returns:
            Encrypted Aadhaar string.

        Raises:
            InvalidDataError: If the Aadhaar format is invalid.
            EncryptionError: If encryption fails.
        """
        # Strip whitespace and hyphens
        clean = aadhaar.replace(" ", "").replace("-", "")
        if not clean.isdigit() or len(clean) != 12:
            from app.core.exceptions import InvalidDataError
            raise InvalidDataError(
                message="Invalid Aadhaar number format",
                field_errors={"aadhaar": "Must be exactly 12 digits"},
            )
        encrypted = self.encrypt(clean)
        logger.info("Aadhaar encrypted (last4=****%s)", clean[-4:])
        return encrypted

    def decrypt_aadhaar(self, ciphertext: str) -> str:
        """
        Decrypt an Aadhaar number. Emits an audit log.

        Args:
            ciphertext: Encrypted Aadhaar from :meth:`encrypt_aadhaar`.

        Returns:
            Plain 12-digit Aadhaar string.

        Raises:
            EncryptionError: If decryption fails.
        """
        plaintext = self.decrypt(ciphertext)
        # Audit log — never log the actual value
        logger.info(
            "AUDIT: Aadhaar decrypted (last4=****%s)",
            plaintext[-4:] if len(plaintext) >= 4 else "????",
        )
        return plaintext

    def encrypt_payment_key(self, key: str) -> str:
        """
        Encrypt a payment gateway key/secret.

        Args:
            key: Raw payment key string (Razorpay key_id or key_secret).

        Returns:
            Encrypted key string.

        Raises:
            EncryptionError: If encryption fails.
        """
        if not key:
            raise EncryptionError(details={"reason": "Cannot encrypt empty payment key"})
        encrypted = self.encrypt(key)
        logger.info("Payment key encrypted (length=%d)", len(key))
        return encrypted

    def decrypt_payment_key(self, ciphertext: str) -> str:
        """
        Decrypt a payment gateway key/secret. Emits an audit log.

        Args:
            ciphertext: Encrypted key from :meth:`encrypt_payment_key`.

        Returns:
            Plain payment key string.

        Raises:
            EncryptionError: If decryption fails.
        """
        plaintext = self.decrypt(ciphertext)
        logger.info("AUDIT: Payment key decrypted (length=%d)", len(plaintext))
        return plaintext

    def encrypt_bank_details(self, details: dict[str, Any]) -> str:
        """
        Encrypt bank account details as a dict.

        Typical keys: ``account_number``, ``ifsc_code``, ``account_holder``.

        Args:
            details: Dict of bank account fields.

        Returns:
            Encrypted string.
        """
        encrypted = self.encrypt_dict(details)
        logger.info("Bank details encrypted (fields=%d)", len(details))
        return encrypted

    def decrypt_bank_details(self, ciphertext: str) -> dict[str, Any]:
        """
        Decrypt bank account details. Emits an audit log.

        Args:
            ciphertext: Encrypted string from :meth:`encrypt_bank_details`.

        Returns:
            Dict with bank detail fields.
        """
        details = self.decrypt_dict(ciphertext)
        logger.info("AUDIT: Bank details decrypted (fields=%d)", len(details))
        return details
