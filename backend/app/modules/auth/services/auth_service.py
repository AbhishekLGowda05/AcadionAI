"""
Auth Service — Core Authentication & User Provisioning Business Logic

Handles:
- Login with brute-force protection
- Logout with session invalidation
- JWT refresh
- Phone-based OTP forgot-password (no email)
- Password reset / change
- Principal self-signup (atomic school + user creation)
- Single-user creation (admin)
- Bulk import job orchestration

Transaction ownership: This service calls ``session.commit()`` and manages
rollbacks.  Repositories only ``flush()``.  Supabase user creation is
always wrapped with a compensating-delete on DB failure.

CRITICAL: The dummy email ``{username}.{school_id}@acadion.internal`` must
**never** appear in any log line, response body, or error message.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import secrets
from typing import TYPE_CHECKING, Any

from app.core.config import settings
from app.core.exceptions import (
    AuthenticationError,
    ExternalServiceError,
    InsufficientPermissionsError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from sqlalchemy import text
from app.modules.auth.schemas import (
    AuthUserInfo,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LoginResponse,
    MeResponse,
    PrincipalSignupRequest,
    RefreshRequest,
    ResetPasswordRequest,
    TokenPair,
    VerifyOTPRequest,
    VerifyOTPResponse,
)
from app.modules.core.repositories import (
    AuditRepository,
    ProfileRepository,
    RoleRepository,
    SchoolRepository,
)
from app.modules.core.schemas import (
    BulkImportJobResponse,
    BulkImportRequest,
    BulkImportStatusResponse,
    CreateUserWithAuthRequest,
    ProfileResponse,
)
from app.modules.core.services import ProfileService

if TYPE_CHECKING:
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.infrastructure.otp_store import OTPStore
    from app.infrastructure.redis_client import RedisClient
    from app.infrastructure.sms_client import SMSClient

logger = get_logger(__name__)


class AuthService:
    """
    Service layer for all authentication and user-provisioning operations.

    Instantiated per-request by the router's ``get_auth_service`` dependency.
    """

    def __init__(
        self,
        db: AsyncSession,
        redis: RedisClient,
        sms_client: SMSClient,
        otp_store: OTPStore,
        http_client: httpx.AsyncClient,
    ) -> None:
        self.db = db
        self.redis = redis
        self.sms_client = sms_client
        self.otp_store = otp_store
        self.http_client = http_client

        # Repositories (share the same session)
        self.profile_repo = ProfileRepository(db)
        self.role_repo = RoleRepository(db)
        self.audit_repo = AuditRepository(db)
        self.school_repo = SchoolRepository(db)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_identifier(username: str, school_id: int) -> str:
        """Build the OTP / rate-limit identifier (NOT the dummy email)."""
        return f"{username}.{school_id}"

    @staticmethod
    def _build_dummy_email(username: str, school_id: int) -> str:
        """
        Construct the internal-only Supabase email.

        NEVER log, return, or expose this value.
        """
        return f"{username}.{school_id}@acadion.internal"

    @staticmethod
    def _extract_username_from_dummy(dummy_email: str) -> str:
        """Derive the public username from a dummy email address."""
        # "{username}.{school_id}@acadion.internal" -> split on '@', then
        # drop the last ".{school_id}" segment.
        local_part = dummy_email.split("@")[0]
        parts = local_part.rsplit(".", 1)
        return parts[0] if len(parts) == 2 else local_part

    def _utcnow(self) -> dt.datetime:
        return dt.datetime.now(dt.timezone.utc)

    async def _set_user_active_state(self, user_id: str, is_active: bool) -> None:
        """
        Write or clear the Redis deactivation flag for a user.

        When ``is_active=False``, sets ``user:{user_id}:is_active`` to ``"0"``
        with a 1-hour TTL.  ``get_current_user`` checks this key and rejects
        the request immediately.

        When ``is_active=True``, deletes the key so the JWT is trusted again.
        """
        key = f"user:{user_id}:is_active"
        if not is_active:
            await self.redis.set(key, "0", ttl=3600)
        else:
            await self.redis.delete(key)

    async def _set_user_role_override(self, user_id: str, role_name: str) -> None:
        """
        Write the authoritative role into Redis so ``get_current_user``
        can override the stale JWT claim.

        TTL = 2 hours (longer than JWT lifetime) to ensure coverage.
        """
        key = f"user:{user_id}:role_override"
        await self.redis.set(key, role_name, ttl=7200)

    # ------------------------------------------------------------------
    # Supabase Admin helpers (raw httpx — no Python SDK)
    # ------------------------------------------------------------------

    async def _supabase_sign_in(
        self, dummy_email: str, password: str,
    ) -> dict[str, Any]:
        """
        Authenticate via Supabase GoTrue token endpoint.

        Returns the parsed JSON response on success.
        Raises ``AuthenticationError`` on any failure.
        """
        url = f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password"
        headers = {
            "apikey": settings.SUPABASE_ANON_KEY,
            "Content-Type": "application/json",
        }
        payload = {"email": dummy_email, "password": password}

        try:
            resp = await self.http_client.post(url, json=payload, headers=headers)

            if resp.status_code != 200:
                raise AuthenticationError("Invalid credentials.")

            return resp.json()
        except AuthenticationError:
            raise
        except Exception as exc:
            logger.error("Supabase sign-in network error: %s", exc)
            raise ExternalServiceError("Supabase") from exc

    async def _supabase_refresh(self, refresh_token: str) -> dict[str, Any]:
        """Refresh a session via Supabase GoTrue."""
        url = f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=refresh_token"
        headers = {
            "apikey": settings.SUPABASE_ANON_KEY,
            "Content-Type": "application/json",
        }
        payload = {"refresh_token": refresh_token}

        try:
            resp = await self.http_client.post(url, json=payload, headers=headers)

            if resp.status_code != 200:
                raise AuthenticationError(
                    "Session expired. Please log in again.",
                )

            return resp.json()
        except AuthenticationError:
            raise
        except Exception as exc:
            logger.error("Supabase refresh network error: %s", exc)
            raise ExternalServiceError("Supabase") from exc

    async def _supabase_create_user(
        self, dummy_email: str, password: str, school_id: int, role_name: str,
    ) -> str:
        """
        Create a Supabase auth user via the Admin API.

        Returns the user UUID string.
        """
        url = f"{settings.SUPABASE_URL}/auth/v1/admin/users"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "email": dummy_email,
            "password": password,
            "email_confirm": True,
            "app_metadata": {
                "school_id": school_id,
                "role": role_name,
            },
        }

        try:
            resp = await self.http_client.post(url, json=payload, headers=headers)

            if resp.status_code not in (200, 201):
                body = resp.json() if resp.status_code < 500 else {}
                error_msg = body.get("msg", body.get("message", f"HTTP {resp.status_code}"))
                raise ExternalServiceError(
                    "Supabase",
                    details={"reason": error_msg},
                )

            data = resp.json()
            return data["id"]
        except ExternalServiceError:
            raise
        except Exception as exc:
            logger.error("Supabase create-user network error: %s", exc)
            raise ExternalServiceError("Supabase") from exc

    async def _supabase_delete_user(self, user_id: str) -> None:
        """Compensating action — delete a Supabase auth user."""
        url = f"{settings.SUPABASE_URL}/auth/v1/admin/users/{user_id}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        }

        try:
            resp = await self.http_client.delete(url, headers=headers)
            logger.warning(
                "Compensating action: deleted Supabase user %s (status=%d)",
                user_id[:8],
                resp.status_code,
            )
        except Exception as exc:
            logger.error(
                "CRITICAL: Failed to delete orphaned Supabase user %s: %s",
                user_id[:8],
                exc,
            )

    async def _supabase_update_password(
        self, user_id: str, new_password: str,
    ) -> None:
        """Update a user's password via Supabase Admin API."""
        url = f"{settings.SUPABASE_URL}/auth/v1/admin/users/{user_id}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "application/json",
        }
        payload = {"password": new_password}

        try:
            resp = await self.http_client.patch(url, json=payload, headers=headers)

            if resp.status_code not in (200, 201):
                raise ExternalServiceError(
                    "Supabase",
                    details={"reason": f"Password update failed (HTTP {resp.status_code})"},
                )
        except ExternalServiceError:
            raise
        except Exception as exc:
            logger.error("Supabase update-password error: %s", exc)
            raise ExternalServiceError("Supabase") from exc

    async def _supabase_sign_out(self, user_id: str) -> None:
        """Invalidate all sessions for a user via Supabase Admin API."""
        url = f"{settings.SUPABASE_URL}/auth/v1/admin/users/{user_id}/sessions"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        try:
            resp = await self.http_client.delete(url, headers=headers)
            if resp.status_code >= 400:
                logger.warning(
                    "Supabase session revocation for user %s returned status=%d",
                    user_id[:8],
                    resp.status_code,
                )
        except Exception as exc:
            logger.warning("Supabase sign-out for user %s failed: %s", user_id[:8], exc)

    # ------------------------------------------------------------------
    # Audit helper
    # ------------------------------------------------------------------

    async def _audit(
        self,
        *,
        user_id: str,
        action: str,
        table_name: str,
        record_id: str,
        ip_address: str | None = None,
        school_id: int | None = None,
        old_data: dict[str, Any] | None = None,
        new_data: dict[str, Any] | None = None,
    ) -> None:
        """Write an audit log entry.  ``school_id`` is silently dropped by repo."""
        await self.audit_repo.log_action({
            "school_id": school_id,
            "user_id": user_id,
            "action": action,
            "table_name": table_name,
            "record_id": record_id,
            "ip_address": ip_address,
            "created_at": self._utcnow(),
            "old_data": old_data,
            "new_data": new_data,
        })

    # ==================================================================
    # LOGIN
    # ==================================================================

    async def login(
        self,
        request: LoginRequest,
        ip_address: str,
        request_id: str,
    ) -> LoginResponse:
        """
        Authenticate a user and return tokens + user info.

        Enforces brute-force protection (5 failures / 15 min).
        """
        dummy_email = self._build_dummy_email(request.username, request.school_id)

        # Step 1 — Brute-force check (independent email and IP counters)
        failed_by_email = await self.audit_repo.count_failed_attempts(
            email=dummy_email, minutes=15,
        )
        if failed_by_email >= 5:
            raise AuthenticationError(
                "Too many failed login attempts. Please try again later.",
            )

        failed_by_ip = await self.audit_repo.count_failed_attempts(
            ip_address=ip_address, minutes=15,
        )
        if failed_by_ip >= 20:
            raise AuthenticationError(
                "Too many failed login attempts. Please try again later.",
            )

        # Step 2 — Supabase authentication
        try:
            auth_data = await self._supabase_sign_in(dummy_email, request.password)
        except AuthenticationError:
            # Log failed attempt
            await self.audit_repo.log_login_attempt({
                "email": dummy_email,
                "ip_address": ip_address,
                "success": False,
                "attempt_time": self._utcnow(),
            })
            await self.db.commit()
            raise AuthenticationError("Invalid credentials.") from None
        except ExternalServiceError:
            raise

        # Extract user id from Supabase response
        supabase_user_id = auth_data.get("user", {}).get("id", "")
        if not supabase_user_id:
            raise AuthenticationError("Invalid credentials.")

        # Step 3 — Profile validation
        from uuid import UUID as _UUID

        profile = await self.profile_repo.get_profile_with_roles(
            _UUID(supabase_user_id), request.school_id,
        )
        if profile is None:
            await self.audit_repo.log_login_attempt({
                "email": dummy_email,
                "ip_address": ip_address,
                "success": False,
                "attempt_time": self._utcnow(),
            })
            await self.db.commit()
            raise AuthenticationError("Invalid credentials.")

        if not profile.is_active:
            await self.audit_repo.log_login_attempt({
                "email": dummy_email,
                "ip_address": ip_address,
                "success": False,
                "attempt_time": self._utcnow(),
            })
            await self.db.commit()
            raise AuthenticationError("Your account has been deactivated.")

        if profile.school_id != request.school_id:
            await self.audit_repo.log_login_attempt({
                "email": dummy_email,
                "ip_address": ip_address,
                "success": False,
                "attempt_time": self._utcnow(),
            })
            await self.db.commit()
            raise AuthenticationError("Invalid credentials.")

        # Step 4 — Role (eager-loaded on profile)
        user_roles = profile.user_roles
        role_name = user_roles[0].role.role_name if user_roles else "unknown"

        # Step 5 — Success: log attempt + audit
        await self.audit_repo.log_login_attempt({
            "email": dummy_email,
            "ip_address": ip_address,
            "success": True,
            "attempt_time": self._utcnow(),
        })

        await self._audit(
            user_id=supabase_user_id,
            action="LOGIN",
            table_name="login_attempts",
            record_id=supabase_user_id,
            ip_address=ip_address,
            school_id=request.school_id,
        )

        await self.db.commit()

        # Build response — no dummy email ever exposed
        access_token = auth_data.get("access_token", "")
        refresh_token = auth_data.get("refresh_token", "")
        expires_in = auth_data.get("expires_in", 3600)

        return LoginResponse(
            token=TokenPair(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in=expires_in,
            ),
            user=AuthUserInfo(
                user_id=supabase_user_id,
                username=request.username,
                first_name=profile.first_name or "",
                last_name=profile.last_name or "",
                role=role_name,
                school_id=request.school_id,
                is_active=profile.is_active,
            ),
        )

    # ==================================================================
    # LOGOUT
    # ==================================================================

    async def logout(
        self,
        current_user: dict[str, Any],
        ip_address: str,
        request_id: str,
    ) -> None:
        """Invalidate the user's session and clear cache."""
        user_id = current_user["user_id"]

        await self._supabase_sign_out(user_id)

        # Invalidate me-cache and auth cache keys
        await self.redis.delete(f"user:{user_id}:me")
        await self.redis.delete(f"user:{user_id}:is_active")
        await self.redis.delete(f"user:{user_id}:role_override")

        await self._audit(
            user_id=user_id,
            action="LOGOUT",
            table_name="profiles",
            record_id=user_id,
            ip_address=ip_address,
            school_id=current_user.get("school_id"),
        )
        await self.db.commit()

    # ==================================================================
    # GET ME
    # ==================================================================

    async def get_me(self, current_user: dict[str, Any]) -> MeResponse:
        """
        Return the current user's profile (Redis-cached, 300s TTL).
        """
        user_id = current_user["user_id"]
        school_id = current_user["school_id"]
        cache_key = f"user:{user_id}:me"

        # Check cache
        cached = await self.redis.get_json(cache_key)
        if cached is not None:
            return MeResponse(**cached)

        # Cache miss — query DB
        from uuid import UUID as _UUID

        profile = await self.profile_repo.get_profile(_UUID(user_id), school_id)
        if profile is None:
            raise ResourceNotFoundError(
                resource_type="Profile",
                resource_id=user_id,
            )

        user_roles = await self.role_repo.get_user_roles(_UUID(user_id))
        role_name = user_roles[0].role.role_name if user_roles else "unknown"

        auth_email = await self.profile_repo.get_auth_email_for_user(
            _UUID(str(user_id)),
        )
        if auth_email and auth_email.endswith("@acadion.internal"):
            username = self._extract_username_from_dummy(auth_email)
        else:
            username = ""

        me_data = MeResponse(
            user_id=str(profile.user_id),
            username=username,
            first_name=profile.first_name,
            last_name=profile.last_name,
            role=role_name,
            school_id=profile.school_id,
            is_active=profile.is_active,
            phone_number=profile.phone_number,
            profile_picture_url=profile.profile_picture_url,
        )

        # Cache (no dummy email in serialised data)
        await self.redis.set_json(cache_key, me_data.model_dump(), ttl=300)
        return me_data

    # ==================================================================
    # REFRESH TOKEN
    # ==================================================================

    async def refresh_token(self, request: RefreshRequest) -> TokenPair:
        """Exchange a refresh token for a new token pair."""
        data = await self._supabase_refresh(request.refresh_token)
        return TokenPair(
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expires_in=data.get("expires_in", 3600),
        )

    # ==================================================================
    # FORGOT PASSWORD
    # ==================================================================

    async def forgot_password(
        self,
        request: ForgotPasswordRequest,
        ip_address: str,
    ) -> ForgotPasswordResponse:
        """
        Initiate a phone-based OTP reset.

        **Always** returns the same response — user enumeration prevention
        is mandatory.
        """
        response = ForgotPasswordResponse()
        identifier = self._build_identifier(request.username, request.school_id)

        # Rate-limit checks — silent returns on breach
        attempt_count = await self.otp_store.get_attempt_count(identifier)
        if attempt_count >= settings.SMS_MAX_ATTEMPTS_PER_HOUR:
            logger.warning(
                "OTP rate limit (per-phone) hit for identifier=%s…",
                identifier[:6],
            )
            return response

        school_daily = await self.otp_store.get_school_daily_count(request.school_id)
        if school_daily >= settings.SMS_MAX_PER_SCHOOL_PER_DAY:
            logger.warning("OTP rate limit (school daily) hit for school=%d", request.school_id)
            return response

        global_daily = await self.otp_store.get_global_daily_count()
        if global_daily >= settings.SMS_DAILY_BUDGET_CAP:
            logger.warning("OTP rate limit (global daily) hit")
            return response

        # Look up the profile directly from the database
        profile = await self.profile_repo.get_profile_by_username(
            request.username, request.school_id,
        )

        if profile is None or not profile.phone_number:
            # Silent return — never reveal user existence
            return response

        # Generate OTP
        otp_code = f"{secrets.randbelow(1000000):06d}"

        # Store in Redis
        stored = await self.otp_store.store_otp(identifier, otp_code)
        if not stored:
            raise ExternalServiceError("Redis")

        # Send SMS (failure is silent to the client)
        sms_result = await self.sms_client.send_otp(profile.phone_number, otp_code)
        if sms_result.success:
            # Only increment counters when SMS was actually delivered
            await self.otp_store.increment_attempt_count(identifier)
            await self.otp_store.increment_school_daily_count(request.school_id)
            await self.otp_store.increment_global_daily_count()
        else:
            logger.error(
                "OTP SMS delivery failed for phone=****%s: %s",
                profile.phone_number[-4:] if profile.phone_number else "????",
                sms_result.error,
            )
            # Clean up the OTP since the user never received it
            await self.otp_store._redis.delete(f"otp:{identifier}")

        return response

    # ==================================================================
    # VERIFY OTP
    # ==================================================================

    async def verify_otp(self, request: VerifyOTPRequest) -> VerifyOTPResponse:
        """Verify the 6-digit OTP and issue a single-use reset token."""
        identifier = self._build_identifier(request.username, request.school_id)

        is_valid = await self.otp_store.verify_otp(identifier, request.otp_code)
        if not is_valid:
            raise AuthenticationError("Invalid or expired OTP.")

        # Look up user to get user_id for the reset token
        profile = await self.profile_repo.get_profile_by_username(
            request.username, request.school_id,
        )
        if profile is None:
            raise AuthenticationError("Invalid or expired OTP.")

        user_id_str = str(profile.user_id)

        # Generate reset token
        reset_token = secrets.token_urlsafe(32)
        await self.otp_store.store_reset_token(
            reset_token,
            {"user_id": user_id_str, "school_id": request.school_id},
        )

        return VerifyOTPResponse(
            reset_token=reset_token,
            expires_in_seconds=900,
        )

    # ==================================================================
    # RESET PASSWORD
    # ==================================================================

    async def reset_password(
        self,
        request: ResetPasswordRequest,
        ip_address: str,
        request_id: str,
    ) -> None:
        """Consume the reset token and set a new password."""
        payload = await self.otp_store.consume_reset_token(request.reset_token)
        if payload is None:
            raise AuthenticationError("Reset token is invalid or has expired.")

        user_id = payload.get("user_id", "") if isinstance(payload, dict) else str(payload)

        await self._supabase_update_password(user_id, request.new_password)

        await self._audit(
            user_id=user_id,
            action="PASSWORD_RESET",
            table_name="profiles",
            record_id=user_id,
            ip_address=ip_address,
            school_id=payload.get("school_id") if isinstance(payload, dict) else None,
        )
        await self.db.commit()

    # ==================================================================
    # CHANGE PASSWORD
    # ==================================================================

    async def change_password(
        self,
        request: Any,
        current_user: dict[str, Any],
        ip_address: str,
        request_id: str,
    ) -> None:
        """
        Change the authenticated user's password.

        Re-authenticates with the current password first.
        """
        user_id = current_user["user_id"]
        school_id = current_user["school_id"]

        # Reconstruct dummy email from profile — never read it from the JWT
        from uuid import UUID as _UUID

        profile = await self.profile_repo.get_profile(_UUID(user_id), school_id)
        if profile is None:
            raise ResourceNotFoundError(resource_type="Profile", resource_id=user_id)
        dummy_email = await self.profile_repo.get_auth_email_for_user(_UUID(user_id))
        if not dummy_email:
            raise ResourceNotFoundError(resource_type="Profile", resource_id=user_id)

        # Brute-force guard (same thresholds as login)
        failed_by_email = await self.audit_repo.count_failed_attempts(
            email=dummy_email, minutes=15,
        )
        if failed_by_email >= 5:
            raise AuthenticationError(
                "Too many failed login attempts. Please try again later.",
            )

        failed_by_ip = await self.audit_repo.count_failed_attempts(
            ip_address=ip_address, minutes=15,
        )
        if failed_by_ip >= 20:
            raise AuthenticationError(
                "Too many failed login attempts. Please try again later.",
            )

        # Verify current password by re-authenticating
        try:
            await self._supabase_sign_in(dummy_email, request.current_password)
        except AuthenticationError:
            # Log the failed attempt before re-raising
            await self.audit_repo.log_login_attempt({
                "email": dummy_email,
                "ip_address": ip_address,
                "success": False,
                "attempt_time": self._utcnow(),
            })
            await self.db.commit()
            raise AuthenticationError("Current password is incorrect.") from None

        # Set new password
        await self._supabase_update_password(user_id, request.new_password)

        # Invalidate cache
        await self.redis.delete(f"user:{user_id}:me")

        await self._audit(
            user_id=user_id,
            action="PASSWORD_CHANGED",
            table_name="profiles",
            record_id=user_id,
            ip_address=ip_address,
            school_id=school_id,
        )
        await self.db.commit()

    # ==================================================================
    # ADMIN RESET USER PASSWORD
    # ==================================================================

    async def admin_reset_user_password(
        self,
        request: Any,
        current_user: dict[str, Any],
        ip_address: str,
        request_id: str,
    ) -> None:
        """Reset another user's password (admin only, same school)."""
        from uuid import UUID as _UUID

        target_user_id = str(request.target_user_id)
        admin_school_id = current_user["school_id"]

        # Role guard: JWT claim must be admin
        if current_user.get("role") != "admin":
            raise InsufficientPermissionsError(
                details={"reason": "Only administrators can reset another user's password"},
            )

        # Role guard: verify admin role against DB (not just JWT claim)
        caller_roles = await self.role_repo.get_user_roles(_UUID(current_user["user_id"]))
        caller_role_names = {ur.role.role_name for ur in caller_roles}
        if "admin" not in caller_role_names:
            raise InsufficientPermissionsError(
                details={"reason": "Only administrators can reset another user's password"},
            )

        target_profile = await self.profile_repo.get_profile(
            _UUID(target_user_id), school_id=admin_school_id,
        )
        if target_profile is None:
            raise ResourceNotFoundError(
                resource_type="User",
                resource_id=target_user_id,
            )

        # Block resetting password for deactivated users
        if not target_profile.is_active:
            await self._set_user_active_state(target_user_id, False)
            raise InvalidDataError(
                message="Cannot reset password for a deactivated user.",
            )

        await self._supabase_update_password(target_user_id, request.new_password)

        await self._audit(
            user_id=current_user["user_id"],
            action="ADMIN_PASSWORD_RESET",
            table_name="profiles",
            record_id=target_user_id,
            ip_address=ip_address,
            school_id=admin_school_id,
            new_data={"target_user_id": target_user_id},
        )
        await self.db.commit()

    # ==================================================================
    # PRINCIPAL SIGNUP
    # ==================================================================

    async def principal_signup(
        self,
        request: PrincipalSignupRequest,
        ip_address: str,
        request_id: str,
    ) -> LoginResponse:
        """
        Atomic school + principal creation with compensating actions.

        Steps:
            1. Create school record
            2. Create Supabase auth user (compensating delete on failure)
            3. Create profile
            4. Assign admin role
            5. Commit and auto-login
        """
        supabase_user_created = False
        created_user_id: str | None = None

        try:
            # Step 1 — Create school
            school = await self.school_repo.create_school({
                "name": request.school_name,
                "board": request.board,
                "address": request.address,
            })
            await self.db.flush()
            school_id = school.school_id

            # Step 2 — Create Supabase auth user
            dummy_email = self._build_dummy_email(request.username, school_id)
            created_user_id = await self._supabase_create_user(
                dummy_email, request.password, school_id, "admin",
            )
            supabase_user_created = True

            from uuid import UUID as _UUID

            user_uuid = _UUID(created_user_id)

            # Step 3 — Create profile
            await self.profile_repo.create_profile(
                user_id=user_uuid,
                school_id=school_id,
                profile_data={
                    "first_name": request.first_name,
                    "last_name": request.last_name,
                    "phone_number": request.phone_number,
                },
            )

            # Step 4 — Assign admin role
            admin_role = await self.role_repo.get_role_by_name("admin")
            if admin_role is None:
                raise InvalidDataError(
                    message="Admin role not found in system",
                )
            await self.role_repo.assign_role(user_uuid, admin_role.role_id)

            # Step 5 — Seed school_modules
            # (school must be fully configured or not exist at all)
            await self.db.execute(
                text(
                    "INSERT INTO school_modules "
                    "(school_id, module_id, enabled, plan, enabled_at, enabled_by) "
                    "SELECT :school_id, id, true, 'trial', NOW(), :user_id "
                    "FROM modules "
                    "ON CONFLICT DO NOTHING"
                ),
                {"school_id": school_id, "user_id": created_user_id},
            )

            # Step 6 — Commit
            await self.db.commit()

            # Direct sign-in — skip brute-force checks (user was just created)
            auth_data = await self._supabase_sign_in(dummy_email, request.password)

            return LoginResponse(
                token=TokenPair(
                    access_token=auth_data.get("access_token", ""),
                    refresh_token=auth_data.get("refresh_token", ""),
                    expires_in=auth_data.get("expires_in", 3600),
                ),
                user=AuthUserInfo(
                    user_id=created_user_id,
                    username=request.username,
                    first_name=request.first_name,
                    last_name=request.last_name,
                    role="admin",
                    school_id=school_id,
                    is_active=True,
                ),
            )

        except Exception:
            await self.db.rollback()
            if supabase_user_created and created_user_id:
                await self._supabase_delete_user(created_user_id)
            raise

    # ==================================================================
    # CREATE SINGLE USER (Admin)
    # ==================================================================

    async def create_single_user(
        self,
        request: CreateUserWithAuthRequest,
        current_user: dict[str, Any],
        ip_address: str,
        request_id: str,
    ) -> ProfileResponse:
        """
        Create a single user via the Core ProfileService.

        Compensating action logic lives in ProfileService.create_user_with_auth.
        """
        from app.infrastructure import encryption_service, storage_client

        profile_service = ProfileService(
            self.db, self.redis, encryption_service, storage_client,
        )
        result = await profile_service.create_user_with_auth(
            request, current_user, ip_address=ip_address,
        )

        await self._audit(
            user_id=current_user["user_id"],
            action="ADMIN_CREATE_USER",
            table_name="profiles",
            record_id=str(result.user_id),
            ip_address=ip_address,
            school_id=current_user["school_id"],
            new_data={"username": request.username, "role": request.role_name},
        )
        await self.db.commit()

        return result

    # ==================================================================
    # BULK IMPORT
    # ==================================================================

    async def start_bulk_import(
        self,
        request: BulkImportRequest,
        current_user: dict[str, Any],
        ip_address: str,
        request_id: str,
    ) -> BulkImportJobResponse:
        """
        Validate records and queue a background import job.
        """
        import uuid as _uuid_mod

        # Step 1 — Check for duplicate usernames within the batch
        usernames = [r.username for r in request.records]
        if len(usernames) != len(set(usernames)):
            duplicates = [u for u in usernames if usernames.count(u) > 1]
            raise InvalidDataError(
                message=f"Duplicate usernames in batch: {list(set(duplicates))}",
            )

        # Step 2 — Generate job_id
        job_id = str(_uuid_mod.uuid4())

        # Step 3 — Store job metadata in Redis
        job_meta = {
            "job_id": job_id,
            "school_id": current_user["school_id"],
            "status": "pending",
            "total": len(request.records),
            "processed": 0,
            "succeeded": 0,
            "failed": 0,
            "errors": [],
            "submitted_by": current_user["user_id"],
            "submitted_at": self._utcnow().isoformat(),
        }
        await self.redis.set_json(
            f"bulk_import:{job_id}",
            job_meta,
            ttl=86400,
        )

        # Step 4 — Schedule background job (APScheduler is the ONLY path)
        try:
            from app.workers.scheduler import get_scheduler

            scheduler = get_scheduler()
            if not scheduler or not scheduler.running:
                # Clean up the Redis metadata — no phantom jobs
                await self.redis.set_json(
                    f"bulk_import:{job_id}",
                    {**job_meta, "status": "failed"},
                    ttl=86400,
                )
                raise ExternalServiceError(
                    "BackgroundScheduler",
                    details={"reason": "Background job scheduler is not running. Please contact support."},
                )

            scheduler.add_job(
                _process_bulk_import_job,
                args=[job_id, request.model_dump(), current_user["school_id"]],
                id=job_id,
                replace_existing=True,
            )
        except ExternalServiceError:
            raise
        except Exception as exc:
            logger.error("Failed to schedule bulk import job %s: %s", job_id[:8], exc)
            # Clean up the Redis metadata — no phantom jobs
            await self.redis.set_json(
                f"bulk_import:{job_id}",
                {**job_meta, "status": "failed"},
                ttl=86400,
            )
            raise ExternalServiceError(
                "BackgroundScheduler",
                details={"reason": "Background job scheduler is not running. Please contact support."},
            ) from exc

        # Step 5 — Return immediately
        return BulkImportJobResponse(
            job_id=job_id,
            status="pending",
            total=len(request.records),
            message="Import job queued. Poll the status endpoint for progress.",
        )

    async def get_bulk_import_status(
        self,
        job_id: str,
        current_user: dict[str, Any],
    ) -> BulkImportStatusResponse:
        """Read bulk import job status from Redis."""
        cache_key = f"bulk_import:{job_id}"
        job_data = await self.redis.get_json(cache_key)

        if job_data is None:
            raise ResourceNotFoundError(
                resource_type="BulkImportJob",
                resource_id=job_id,
            )

        # Security check: school_id must match
        if int(job_data.get("school_id", 0)) != int(current_user["school_id"]):
            raise InsufficientPermissionsError(
                details={"reason": "Job belongs to a different school"},
            )

        return BulkImportStatusResponse(
            job_id=job_data["job_id"],
            status=job_data["status"],
            total=job_data["total"],
            processed=job_data.get("processed", 0),
            succeeded=job_data.get("succeeded", 0),
            failed=job_data.get("failed", 0),
            errors=job_data.get("errors", []),
            school_id=job_data["school_id"],
        )


# ======================================================================
# Background Job (module-level function for APScheduler)
# ======================================================================

async def _process_bulk_import_job(
    job_id: str,
    request_data: dict[str, Any],
    school_id: int,
) -> None:
    """
    Background worker that processes bulk import records.

    Creates its own ``AsyncSession`` — never reuses the request-scoped session.
    """
    from app.db.session import async_session_maker
    from app.infrastructure import encryption_service, storage_client
    from app.infrastructure.redis_client import RedisClient, get_raw_redis

    raw_redis = get_raw_redis()
    redis = RedisClient(raw_redis)
    cache_key = f"bulk_import:{job_id}"

    # Update status to running
    job_meta = await redis.get_json(cache_key) or {}
    job_meta["status"] = "running"
    await redis.set_json(cache_key, job_meta, ttl=86400)

    records = request_data.get("records", [])
    batch_size = settings.BULK_IMPORT_BATCH_SIZE
    rate_limit_seconds = settings.BULK_IMPORT_RATE_LIMIT_SECONDS

    processed = 0
    succeeded = 0
    failed = 0
    errors: list[dict[str, Any]] = []

    # Mock a current_user dict for create_user_with_auth
    admin_user = {
        "user_id": job_meta.get("submitted_by", "system"),
        "school_id": school_id,
        "role": "admin",
        "is_active": True,
    }

    for batch_start in range(0, len(records), batch_size):
        batch = records[batch_start: batch_start + batch_size]

        async with async_session_maker() as session:
            profile_service = ProfileService(
                session, redis, encryption_service, storage_client,
            )
            for i, record_data in enumerate(batch):
                row_index = batch_start + i
                try:
                    req = CreateUserWithAuthRequest(**record_data)
                    await profile_service.create_user_with_auth(
                        req, admin_user, ip_address=None,
                    )
                    succeeded += 1
                except Exception as exc:
                    failed += 1
                    errors.append({"row_index": row_index, "reason": str(exc)})
                    logger.warning(
                        "Bulk import row %d failed for job %s: %s",
                        row_index,
                        job_id[:8],
                        exc,
                    )

                processed += 1

        # Update progress in Redis
        job_meta["processed"] = processed
        job_meta["succeeded"] = succeeded
        job_meta["failed"] = failed
        job_meta["errors"] = errors
        await redis.set_json(cache_key, job_meta, ttl=86400)

        # Rate-limit between batches
        if batch_start + batch_size < len(records):
            await asyncio.sleep(rate_limit_seconds)

    # Final status
    job_meta["status"] = "failed" if succeeded == 0 and failed > 0 else "completed"
    job_meta["processed"] = processed
    job_meta["succeeded"] = succeeded
    job_meta["failed"] = failed
    job_meta["errors"] = errors
    await redis.set_json(cache_key, job_meta, ttl=86400)

    logger.info(
        "Bulk import job %s completed: %d/%d succeeded, %d failed",
        job_id[:8],
        succeeded,
        len(records),
        failed,
    )
