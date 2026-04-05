"""
tests/modules/auth/test_auth_module.py

Comprehensive unit-test suite for the Acadion ERP auth module.

Covers:
    - OTPStore        (TestOTPStore)
    - AuthService     (TestAuthService)
    - ProfileService  (TestProfileServiceDeactivation)
    - RedisClient     (TestRedisClient)

Architecture invariants enforced throughout:
    1. school_id always from current_user["school_id"] — never from request body
       (except login / principal_signup).
    2. Dummy email *@acadion.internal never appears in responses, logs, or
       exception messages.
    3. Repositories flush(); Services commit(). Never assert commit() inside a
       repository mock.
    4. RedisClient swallows exceptions and returns None/False — fail-open.
    5. AuthService always receives a real httpx.AsyncClient mock (never None).
    6. All Supabase calls mocked at the httpx level.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, call, patch

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

# ---------------------------------------------------------------------------
# Local imports
# ---------------------------------------------------------------------------
from app.infrastructure.otp_store import OTPStore, _hash_otp
from app.infrastructure.redis_client import RedisClient
from app.infrastructure.sms_client import SMSClient, SMSSendResult
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    ResetPasswordRequest,
    VerifyOTPRequest,
)
from app.modules.auth.services import AuthService
from app.modules.core.services import ProfileService

# ---------------------------------------------------------------------------
# Helpers / constants
# ---------------------------------------------------------------------------

_USER_ID = str(uuid.uuid4())
_SCHOOL_ID = 42
_PHONE = "+919876543210"
_USERNAME = "testuser"
_DUMMY_EMAIL = f"{_USERNAME}.{_SCHOOL_ID}@acadion.internal"

# ---------------------------------------------------------------------------
# Shared factories
# ---------------------------------------------------------------------------


def _make_profile(
    *,
    is_active: bool = True,
    phone_number: str | None = _PHONE,
    school_id: int = _SCHOOL_ID,
    username: str = _USERNAME,
):
    """Return a lightweight profile mock that matches ORM expectations.

    All fields that ProfileResponse.model_validate() reads must be set to
    properly-typed values — MagicMock auto-attributes are not valid Pydantic
    field values and cause ValidationError.
    """
    import datetime as _dt

    p = MagicMock()
    p.user_id = uuid.UUID(_USER_ID)
    p.school_id = school_id
    p.is_active = is_active
    p.username = username
    p.first_name = "Test"
    p.last_name = "User"
    p.phone_number = phone_number
    p.profile_picture_url = None
    p.aadhaar_last4 = None
    # Fields required by ProfileResponse schema (from_attributes=True reads these)
    p.date_of_birth = _dt.date(2000, 1, 15)
    p.gender = "male"
    p.aadhaar_encrypted = None
    p.last_login_at = None
    p.created_at = _dt.datetime(2024, 1, 1, 0, 0, 0, tzinfo=_dt.timezone.utc)
    p.updated_at = _dt.datetime(2024, 1, 1, 0, 0, 0, tzinfo=_dt.timezone.utc)
    return p


def _make_current_user(
    *,
    user_id: str = _USER_ID,
    school_id: int = _SCHOOL_ID,
    role: str = "admin",
) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "school_id": school_id,
        "role": role,
        "is_active": True,
    }


def _make_supabase_sign_in_response(
    *,
    user_id: str = _USER_ID,
    access_token: str = "access.token.here",
    refresh_token: str = "refresh.token.here",
    expires_in: int = 3600,
) -> dict[str, Any]:
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": expires_in,
        "user": {"id": user_id},
    }


# ===========================================================================
# FIXTURES
# ===========================================================================


@pytest.fixture()
def mock_redis() -> AsyncMock:
    """Per-test RedisClient mock that returns safe defaults."""
    r = AsyncMock(spec=RedisClient)
    r.get.return_value = None
    r.getdel.return_value = None
    r.set.return_value = True
    r.delete.return_value = True
    r.incr.return_value = None
    r.expire.return_value = True
    r.get_int.return_value = None
    r.get_json.return_value = None
    r.set_json.return_value = True
    r.ttl.return_value = -2
    return r


@pytest.fixture()
def mock_db() -> AsyncMock:
    """Per-test AsyncSession mock."""
    db = AsyncMock(spec=AsyncSession)
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.flush = AsyncMock()
    db.execute = AsyncMock()
    return db


@pytest.fixture()
def mock_sms() -> AsyncMock:
    """SMSClient mock that returns success by default."""
    sms = AsyncMock(spec=SMSClient)
    sms.send_otp.return_value = SMSSendResult(success=True, provider_ref="ref123")
    return sms


@pytest.fixture()
def mock_http() -> AsyncMock:
    """httpx.AsyncClient mock wired to a default 200 sign-in response."""
    client = AsyncMock(spec=httpx.AsyncClient)
    client.post.return_value = MagicMock(
        status_code=200,
        json=lambda: _make_supabase_sign_in_response(),
    )
    client.delete.return_value = MagicMock(status_code=200)
    client.patch.return_value = MagicMock(status_code=200)
    return client


@pytest.fixture()
def otp_store(mock_redis: AsyncMock) -> OTPStore:
    """OTPStore backed by the mock Redis client."""
    return OTPStore(mock_redis)


@pytest.fixture()
def auth_service(
    mock_db: AsyncMock,
    mock_redis: AsyncMock,
    mock_sms: AsyncMock,
    mock_http: AsyncMock,
) -> AuthService:
    """AuthService with all external deps mocked."""
    from app.modules.auth.tests.conftest import make_role, make_user_role

    otp = OTPStore(mock_redis)
    service = AuthService(
        db=mock_db,
        redis=mock_redis,
        sms_client=mock_sms,
        otp_store=otp,
        http_client=mock_http,
    )
    # Wire repository mocks
    service.profile_repo = AsyncMock()
    service.role_repo = AsyncMock()
    service.audit_repo = AsyncMock()
    service.school_repo = AsyncMock()
    service.audit_repo.count_failed_attempts = AsyncMock(return_value=0)
    service.audit_repo.log_login_attempt = AsyncMock()
    service.audit_repo.log_action = AsyncMock()
    service.role_repo.get_role_by_name = AsyncMock(
        return_value=make_role(role_id=1, role_name="admin")
    )
    service.role_repo.assign_role = AsyncMock()
    service.role_repo.get_user_roles = AsyncMock(
        return_value=[make_user_role(role_name="admin")]
    )
    return service


@pytest.fixture()
def profile_service(
    mock_db: AsyncMock,
    mock_redis: AsyncMock,
) -> ProfileService:
    """ProfileService with all external deps mocked."""
    enc = MagicMock()
    storage = MagicMock()
    svc = ProfileService(session=mock_db, redis=mock_redis, encryption=enc, storage=storage)
    svc.profile_repo = AsyncMock()
    svc.audit_repo = AsyncMock()
    svc.audit_repo.log_action = AsyncMock()
    return svc


# ===========================================================================
# TestOTPStore
# ===========================================================================


class TestOTPStore:
    """Unit tests for OTPStore — all Redis operations are mocked."""

    # ------------------------------------------------------------------
    # store_otp
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_store_otp_stores_sha256_hash_not_plaintext(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Stored value is the SHA-256 hash of the OTP, never plaintext."""
        otp_code = "482910"
        await otp_store.store_otp(_PHONE, otp_code)

        call_args = mock_redis.set.call_args
        stored_value = call_args[0][1]  # positional arg: value
        expected_hash = _hash_otp(otp_code)
        assert stored_value == expected_hash
        assert stored_value != otp_code  # plaintext must NOT be stored

    @pytest.mark.asyncio
    async def test_store_otp_sets_ttl(self, otp_store: OTPStore, mock_redis: AsyncMock) -> None:
        """store_otp passes a positive TTL to Redis.set."""
        await otp_store.store_otp(_PHONE, "123456")
        call_args = mock_redis.set.call_args
        ttl = call_args[1].get("ttl") or call_args[0][2]
        assert isinstance(ttl, int) and ttl > 0

    # ------------------------------------------------------------------
    # verify_otp
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_verify_otp_returns_true_for_correct_code(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Correct OTP code returns True after matching the stored hash."""
        otp_code = "482910"
        mock_redis.getdel.return_value = _hash_otp(otp_code)
        result = await otp_store.verify_otp(_PHONE, otp_code)
        assert result is True

    @pytest.mark.asyncio
    async def test_verify_otp_returns_false_for_wrong_code(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Wrong OTP code returns False even if a hash exists in Redis."""
        mock_redis.getdel.return_value = _hash_otp("999999")
        result = await otp_store.verify_otp(_PHONE, "000000")
        assert result is False

    @pytest.mark.asyncio
    async def test_verify_otp_returns_false_when_key_missing(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Missing or expired Redis key causes verify_otp to return False."""
        mock_redis.getdel.return_value = None
        result = await otp_store.verify_otp(_PHONE, "482910")
        assert result is False

    @pytest.mark.asyncio
    async def test_verify_otp_uses_single_atomic_getdel(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """verify_otp calls getdel exactly once and never calls get or delete separately."""
        mock_redis.getdel.return_value = _hash_otp("123456")
        await otp_store.verify_otp(_PHONE, "123456")
        mock_redis.getdel.assert_called_once()
        mock_redis.get.assert_not_called()
        mock_redis.delete.assert_not_called()

    # ------------------------------------------------------------------
    # consume_reset_token
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_consume_reset_token_returns_payload_for_valid_token(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """A valid token yields the original payload dict."""
        payload = {"user_id": _USER_ID, "school_id": _SCHOOL_ID}
        mock_redis.getdel.return_value = json.dumps(payload)
        result = await otp_store.consume_reset_token("valid-token")
        assert result == payload

    @pytest.mark.asyncio
    async def test_consume_reset_token_returns_none_when_expired(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Expired or missing token returns None."""
        mock_redis.getdel.return_value = None
        result = await otp_store.consume_reset_token("expired-token")
        assert result is None

    @pytest.mark.asyncio
    async def test_consume_reset_token_returns_none_for_corrupted_json(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Corrupted JSON payload returns None instead of raising."""
        mock_redis.getdel.return_value = "NOT_VALID_JSON{{{"
        result = await otp_store.consume_reset_token("bad-token")
        assert result is None

    @pytest.mark.asyncio
    async def test_consume_reset_token_uses_single_atomic_getdel(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """consume_reset_token calls getdel once and never calls get or delete separately."""
        mock_redis.getdel.return_value = json.dumps({"user_id": _USER_ID})
        await otp_store.consume_reset_token("tok")
        mock_redis.getdel.assert_called_once()
        mock_redis.get.assert_not_called()
        mock_redis.delete.assert_not_called()

    # ------------------------------------------------------------------
    # increment_attempt_count
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_increment_attempt_count_sets_ttl_only_on_first_increment(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """expire() is called when the counter is 1 (first increment) and not otherwise."""
        mock_redis.incr.return_value = 1
        await otp_store.increment_attempt_count(_PHONE)
        mock_redis.expire.assert_called_once()

    @pytest.mark.asyncio
    async def test_increment_attempt_count_does_not_set_ttl_on_subsequent_increments(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """expire() is NOT called when the counter is already > 1."""
        mock_redis.incr.return_value = 3
        await otp_store.increment_attempt_count(_PHONE)
        mock_redis.expire.assert_not_called()

    @pytest.mark.asyncio
    async def test_increment_attempt_count_returns_zero_on_redis_failure(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """Redis failure (incr returns None) yields a safe return value of 0."""
        mock_redis.incr.return_value = None
        result = await otp_store.increment_attempt_count(_PHONE)
        assert result == 0

    # ------------------------------------------------------------------
    # increment_school_daily_count
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_increment_school_daily_count_sets_ttl_only_on_first(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """TTL is applied only on the first school-level SMS (counter == 1)."""
        mock_redis.incr.return_value = 1
        await otp_store.increment_school_daily_count(_SCHOOL_ID)
        mock_redis.expire.assert_called_once()

    @pytest.mark.asyncio
    async def test_increment_school_daily_count_skips_ttl_on_subsequent(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """expire() is NOT called when school counter is already > 1."""
        mock_redis.incr.return_value = 5
        await otp_store.increment_school_daily_count(_SCHOOL_ID)
        mock_redis.expire.assert_not_called()

    # ------------------------------------------------------------------
    # Rate-limit counters — Redis miss returns 0
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_attempt_count_returns_zero_on_redis_miss(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """get_attempt_count returns 0 when the Redis key does not exist."""
        mock_redis.get_int.return_value = None
        result = await otp_store.get_attempt_count(_PHONE)
        assert result == 0

    @pytest.mark.asyncio
    async def test_get_school_daily_count_returns_zero_on_redis_miss(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """get_school_daily_count returns 0 when the Redis key does not exist."""
        mock_redis.get_int.return_value = None
        result = await otp_store.get_school_daily_count(_SCHOOL_ID)
        assert result == 0

    @pytest.mark.asyncio
    async def test_get_global_daily_count_returns_zero_on_redis_miss(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """get_global_daily_count returns 0 when the Redis key does not exist."""
        mock_redis.get_int.return_value = None
        result = await otp_store.get_global_daily_count()
        assert result == 0


# ===========================================================================
# TestAuthService
# ===========================================================================


class TestAuthService:
    """Unit tests for AuthService — all external dependencies are mocked."""

    # ------------------------------------------------------------------
    # Helper / static method tests
    # ------------------------------------------------------------------

    def test_build_dummy_email_format(self) -> None:
        """_build_dummy_email returns the correct internal-only format."""
        email = AuthService._build_dummy_email("alice", 7)
        assert email == "alice.7@acadion.internal"

    def test_build_identifier_format(self) -> None:
        """_build_identifier returns username.school_id with no email suffix."""
        identifier = AuthService._build_identifier("alice", 7)
        assert identifier == "alice.7"
        assert "@acadion.internal" not in identifier

    def test_extract_username_from_dummy_strips_suffix_and_domain(self) -> None:
        """_extract_username_from_dummy correctly recovers the plain username."""
        dummy = "alice.7@acadion.internal"
        result = AuthService._extract_username_from_dummy(dummy)
        assert result == "alice"

    def test_extract_username_handles_username_with_dots(self) -> None:
        """_extract_username_from_dummy handles usernames that contain dots."""
        dummy = "first.last.99@acadion.internal"
        result = AuthService._extract_username_from_dummy(dummy)
        assert result == "first.last"

    # ------------------------------------------------------------------
    # login — happy path
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_login_happy_path_returns_login_response(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Successful login returns LoginResponse with correct tokens and user info."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        profile = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "teacher"
        profile.user_roles = [role_mock]
        auth_service.profile_repo.get_profile_with_roles.return_value = profile

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        response = await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")

        assert response.token.access_token == "access.token.here"
        assert response.user.username == _USERNAME
        assert response.user.school_id == _SCHOOL_ID
        assert response.user.user_id == _USER_ID

    @pytest.mark.asyncio
    async def test_login_response_does_not_contain_dummy_email(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """LoginResponse must never expose the internal dummy email."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        profile = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "teacher"
        profile.user_roles = [role_mock]
        auth_service.profile_repo.get_profile_with_roles.return_value = profile

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        response = await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")

        response_str = response.model_dump_json()
        assert "@acadion.internal" not in response_str

    @pytest.mark.asyncio
    async def test_login_calls_db_commit_on_success(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """db.commit() is called after a successful login."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        profile = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        profile.user_roles = [role_mock]
        auth_service.profile_repo.get_profile_with_roles.return_value = profile

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        mock_db.commit.assert_called()

    # ------------------------------------------------------------------
    # login — brute-force protection
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_login_raises_on_email_brute_force(
        self, auth_service: AuthService
    ) -> None:
        """AuthenticationError is raised when email failure count >= 5."""
        from app.core.exceptions import AuthenticationError

        auth_service.audit_repo.count_failed_attempts.side_effect = [5, 0]
        request = LoginRequest(username=_USERNAME, password="Wr0ng@Pass!", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")

    @pytest.mark.asyncio
    async def test_login_raises_on_ip_brute_force(
        self, auth_service: AuthService
    ) -> None:
        """AuthenticationError is raised when IP failure count >= 20."""
        from app.core.exceptions import AuthenticationError

        auth_service.audit_repo.count_failed_attempts.side_effect = [0, 20]
        request = LoginRequest(username=_USERNAME, password="Wr0ng@Pass!", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")

    # ------------------------------------------------------------------
    # login — Supabase failure
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_login_supabase_non_200_raises_and_logs_failed_attempt(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Non-200 from Supabase raises AuthenticationError and logs a failed attempt."""
        from app.core.exceptions import AuthenticationError

        mock_http.post.return_value = MagicMock(
            status_code=401,
            json=lambda: {"error": "invalid_grant"},
        )
        request = LoginRequest(username=_USERNAME, password="Wr0ng@Pass!", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        auth_service.audit_repo.log_login_attempt.assert_called_once()
        call_kwargs = auth_service.audit_repo.log_login_attempt.call_args[0][0]
        assert call_kwargs["success"] is False
        mock_db.commit.assert_called()

    # ------------------------------------------------------------------
    # login — profile validation failures
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_login_profile_not_found_raises_and_logs_failure(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Missing profile raises AuthenticationError and records failed attempt."""
        from app.core.exceptions import AuthenticationError

        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        auth_service.profile_repo.get_profile_with_roles.return_value = None
        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        auth_service.audit_repo.log_login_attempt.assert_called()
        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    async def test_login_inactive_profile_raises_and_logs_failure(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Inactive profile raises AuthenticationError and records failed attempt."""
        from app.core.exceptions import AuthenticationError

        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        auth_service.profile_repo.get_profile_with_roles.return_value = _make_profile(is_active=False)
        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        call_kwargs = auth_service.audit_repo.log_login_attempt.call_args[0][0]
        assert call_kwargs["success"] is False
        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    async def test_login_school_id_mismatch_raises_and_logs_failure(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Profile belonging to a different school raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        # Profile exists but belongs to school 999, not _SCHOOL_ID
        auth_service.profile_repo.get_profile_with_roles.return_value = _make_profile(school_id=999)
        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        mock_db.commit.assert_called()

    # ------------------------------------------------------------------
    # logout
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_logout_calls_supabase_sign_out(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """logout() calls the Supabase session-revocation endpoint."""
        current_user = _make_current_user()
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")
        mock_http.delete.assert_called_once()
        url_called = mock_http.delete.call_args[0][0]
        assert current_user["user_id"] in url_called

    @pytest.mark.asyncio
    async def test_logout_deletes_all_three_redis_cache_keys(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """logout() deletes me, is_active, and role_override keys from Redis."""
        current_user = _make_current_user()
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")
        deleted_keys = [c.args[0] for c in mock_redis.delete.call_args_list]
        assert f"user:{_USER_ID}:me" in deleted_keys
        assert f"user:{_USER_ID}:is_active" in deleted_keys
        assert f"user:{_USER_ID}:role_override" in deleted_keys

    @pytest.mark.asyncio
    async def test_logout_calls_db_commit(
        self, auth_service: AuthService, mock_db: AsyncMock
    ) -> None:
        """logout() commits the session after writing the audit record."""
        current_user = _make_current_user()
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")
        mock_db.commit.assert_called_once()

    # ------------------------------------------------------------------
    # get_me
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_me_cache_hit_returns_from_redis_without_db_call(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_me() returns cached data and skips DB access on cache hit."""
        cached_data = {
            "user_id": _USER_ID,
            "username": _USERNAME,
            "first_name": "Test",
            "last_name": "User",
            "role": "teacher",
            "school_id": _SCHOOL_ID,
            "is_active": True,
            "phone_number": None,
            "profile_picture_url": None,
        }
        mock_redis.get_json.return_value = cached_data
        current_user = _make_current_user()
        result = await auth_service.get_me(current_user)
        assert result.user_id == _USER_ID
        auth_service.profile_repo.get_profile.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_me_cache_miss_queries_db_and_writes_cache(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_me() queries DB on cache miss and writes the result back to Redis."""
        mock_redis.get_json.return_value = None
        profile = _make_profile()
        auth_service.profile_repo.get_profile.return_value = profile
        role_mock = MagicMock()
        role_mock.role.role_name = "teacher"
        auth_service.role_repo.get_user_roles.return_value = [role_mock]

        current_user = _make_current_user()
        result = await auth_service.get_me(current_user)
        assert result.username == _USERNAME
        mock_redis.set_json.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_me_raises_resource_not_found_when_profile_missing(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_me() raises ResourceNotFoundError when profile does not exist in DB."""
        from app.core.exceptions import ResourceNotFoundError

        mock_redis.get_json.return_value = None
        auth_service.profile_repo.get_profile.return_value = None
        current_user = _make_current_user()
        with pytest.raises(ResourceNotFoundError):
            await auth_service.get_me(current_user)

    @pytest.mark.asyncio
    async def test_get_me_never_caches_dummy_email(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """Cached MeResponse payload must not contain the dummy email domain."""
        mock_redis.get_json.return_value = None
        profile = _make_profile()
        auth_service.profile_repo.get_profile.return_value = profile
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        auth_service.role_repo.get_user_roles.return_value = [role_mock]

        current_user = _make_current_user()
        await auth_service.get_me(current_user)

        cached_payload = mock_redis.set_json.call_args[0][1]
        assert "@acadion.internal" not in json.dumps(cached_payload)

    # ------------------------------------------------------------------
    # refresh_token
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_refresh_token_returns_token_pair_on_200(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Successful Supabase refresh returns a TokenPair with both tokens."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: {
                "access_token": "new-access",
                "refresh_token": "new-refresh",
                "expires_in": 3600,
            },
        )
        result = await auth_service.refresh_token(
            RefreshRequest(refresh_token="old-refresh-token")
        )
        assert result.access_token == "new-access"
        assert result.refresh_token == "new-refresh"

    @pytest.mark.asyncio
    async def test_refresh_token_raises_on_non_200(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Non-200 Supabase response raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        mock_http.post.return_value = MagicMock(
            status_code=401,
            json=lambda: {"error": "token_expired"},
        )
        with pytest.raises(AuthenticationError):
            await auth_service.refresh_token(RefreshRequest(refresh_token="bad"))

    # ------------------------------------------------------------------
    # forgot_password — rate-limit silencing
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_forgot_password_silent_on_per_phone_rate_limit(
        self, auth_service: AuthService
    ) -> None:
        """Per-phone rate limit triggers a silent return without sending SMS."""
        with patch.object(
            auth_service.otp_store,
            "get_attempt_count",
            new=AsyncMock(return_value=999),
        ):
            req = ForgotPasswordRequest(
                username=_USERNAME, school_id=_SCHOOL_ID
            )
            response = await auth_service.forgot_password(req, ip_address="1.2.3.4")
            # Should return without error; no SMS
            auth_service.sms_client.send_otp.assert_not_called()
            assert response is not None

    @pytest.mark.asyncio
    async def test_forgot_password_silent_on_school_daily_limit(
        self, auth_service: AuthService
    ) -> None:
        """School daily limit triggers a silent return without sending SMS."""
        with (
            patch.object(
                auth_service.otp_store,
                "get_attempt_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_school_daily_count",
                new=AsyncMock(return_value=999999),
            ),
        ):
            req = ForgotPasswordRequest(username=_USERNAME, school_id=_SCHOOL_ID)
            await auth_service.forgot_password(req, ip_address="1.2.3.4")
            auth_service.sms_client.send_otp.assert_not_called()

    @pytest.mark.asyncio
    async def test_forgot_password_silent_on_global_daily_limit(
        self, auth_service: AuthService
    ) -> None:
        """Global daily budget cap triggers a silent return without sending SMS."""
        with (
            patch.object(
                auth_service.otp_store,
                "get_attempt_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_school_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_global_daily_count",
                new=AsyncMock(return_value=999999),
            ),
        ):
            req = ForgotPasswordRequest(username=_USERNAME, school_id=_SCHOOL_ID)
            await auth_service.forgot_password(req, ip_address="1.2.3.4")
            auth_service.sms_client.send_otp.assert_not_called()

    @pytest.mark.asyncio
    async def test_forgot_password_silent_when_profile_not_found(
        self, auth_service: AuthService
    ) -> None:
        """Unknown username returns the same response silently (no enumeration)."""
        with (
            patch.object(
                auth_service.otp_store,
                "get_attempt_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_school_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_global_daily_count",
                new=AsyncMock(return_value=0),
            ),
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = None
            req = ForgotPasswordRequest(username="ghost", school_id=_SCHOOL_ID)
            response = await auth_service.forgot_password(req, ip_address="1.2.3.4")
            auth_service.sms_client.send_otp.assert_not_called()
            assert response is not None

    @pytest.mark.asyncio
    async def test_forgot_password_silent_when_profile_has_no_phone(
        self, auth_service: AuthService
    ) -> None:
        """Profile with no phone number triggers a silent return."""
        with (
            patch.object(
                auth_service.otp_store,
                "get_attempt_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_school_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_global_daily_count",
                new=AsyncMock(return_value=0),
            ),
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = _make_profile(
                phone_number=None
            )
            req = ForgotPasswordRequest(username=_USERNAME, school_id=_SCHOOL_ID)
            await auth_service.forgot_password(req, ip_address="1.2.3.4")
            auth_service.sms_client.send_otp.assert_not_called()

    @pytest.mark.asyncio
    async def test_forgot_password_increments_all_counters_on_sms_success(
        self, auth_service: AuthService
    ) -> None:
        """All three rate-limit counters are incremented after a successful SMS delivery."""
        with (
            patch.object(
                auth_service.otp_store,
                "get_attempt_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_school_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_global_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "store_otp",
                new=AsyncMock(return_value=True),
            ),
            patch.object(
                auth_service.otp_store,
                "increment_attempt_count",
                new=AsyncMock(return_value=1),
            ) as mock_incr_attempt,
            patch.object(
                auth_service.otp_store,
                "increment_school_daily_count",
                new=AsyncMock(return_value=1),
            ) as mock_incr_school,
            patch.object(
                auth_service.otp_store,
                "increment_global_daily_count",
                new=AsyncMock(return_value=1),
            ) as mock_incr_global,
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = _make_profile()
            auth_service.sms_client.send_otp.return_value = SMSSendResult(
                success=True, provider_ref="ref"
            )
            req = ForgotPasswordRequest(username=_USERNAME, school_id=_SCHOOL_ID)
            await auth_service.forgot_password(req, ip_address="1.2.3.4")
            mock_incr_attempt.assert_called_once()
            mock_incr_school.assert_called_once()
            mock_incr_global.assert_called_once()

    @pytest.mark.asyncio
    async def test_forgot_password_does_not_increment_counters_on_sms_failure(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """SMS failure prevents counter increments and cleans up the stored OTP key."""
        with (
            patch.object(
                auth_service.otp_store,
                "get_attempt_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_school_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "get_global_daily_count",
                new=AsyncMock(return_value=0),
            ),
            patch.object(
                auth_service.otp_store,
                "store_otp",
                new=AsyncMock(return_value=True),
            ),
            patch.object(
                auth_service.otp_store,
                "increment_attempt_count",
                new=AsyncMock(),
            ) as mock_incr_attempt,
            patch.object(
                auth_service.otp_store,
                "increment_school_daily_count",
                new=AsyncMock(),
            ) as mock_incr_school,
            patch.object(
                auth_service.otp_store,
                "increment_global_daily_count",
                new=AsyncMock(),
            ) as mock_incr_global,
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = _make_profile()
            auth_service.sms_client.send_otp.return_value = SMSSendResult(
                success=False, error="provider down"
            )
            req = ForgotPasswordRequest(username=_USERNAME, school_id=_SCHOOL_ID)
            await auth_service.forgot_password(req, ip_address="1.2.3.4")
            mock_incr_attempt.assert_not_called()
            mock_incr_school.assert_not_called()
            mock_incr_global.assert_not_called()
            # OTP key cleanup
            mock_redis.delete.assert_called()

    # ------------------------------------------------------------------
    # verify_otp
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_verify_otp_valid_returns_reset_token_response(
        self, auth_service: AuthService
    ) -> None:
        """Valid OTP returns VerifyOTPResponse containing a reset token."""
        with patch.object(
            auth_service.otp_store,
            "verify_otp",
            new=AsyncMock(return_value=True),
        ), patch.object(
            auth_service.otp_store,
            "store_reset_token",
            new=AsyncMock(return_value=True),
        ):
            profile = _make_profile()
            auth_service.profile_repo.get_profile_by_username.return_value = profile
            req = VerifyOTPRequest(
                username=_USERNAME, school_id=_SCHOOL_ID, otp_code="123456"
            )
            result = await auth_service.verify_otp(req)
            assert result.reset_token is not None
            assert len(result.reset_token) > 0

    @pytest.mark.asyncio
    async def test_verify_otp_invalid_raises_authentication_error(
        self, auth_service: AuthService
    ) -> None:
        """Invalid OTP raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        with patch.object(
            auth_service.otp_store,
            "verify_otp",
            new=AsyncMock(return_value=False),
        ):
            req = VerifyOTPRequest(
                username=_USERNAME, school_id=_SCHOOL_ID, otp_code="000000"
            )
            with pytest.raises(AuthenticationError):
                await auth_service.verify_otp(req)

    @pytest.mark.asyncio
    async def test_verify_otp_profile_not_found_raises_authentication_error(
        self, auth_service: AuthService
    ) -> None:
        """Profile lookup failure after OTP verified raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        with patch.object(
            auth_service.otp_store,
            "verify_otp",
            new=AsyncMock(return_value=True),
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = None
            req = VerifyOTPRequest(
                username="ghost", school_id=_SCHOOL_ID, otp_code="123456"
            )
            with pytest.raises(AuthenticationError):
                await auth_service.verify_otp(req)

    # ------------------------------------------------------------------
    # reset_password
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_reset_password_valid_token_updates_password_and_commits(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """Valid reset token triggers Supabase password update and DB commit."""
        with patch.object(
            auth_service.otp_store,
            "consume_reset_token",
            new=AsyncMock(return_value={"user_id": _USER_ID, "school_id": _SCHOOL_ID}),
        ):
            mock_http.patch.return_value = MagicMock(status_code=200)
            req = ResetPasswordRequest(
                reset_token="valid-token", new_password="NewP@ssw0rd"
            )
            await auth_service.reset_password(req, ip_address="1.2.3.4", request_id="rid")
            mock_http.patch.assert_called_once()
            mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_reset_password_invalid_token_raises_authentication_error(
        self, auth_service: AuthService
    ) -> None:
        """Invalid or expired reset token raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        with patch.object(
            auth_service.otp_store,
            "consume_reset_token",
            new=AsyncMock(return_value=None),
        ):
            req = ResetPasswordRequest(
                reset_token="expired-token", new_password="NewP@ssw0rd"
            )
            with pytest.raises(AuthenticationError):
                await auth_service.reset_password(req, ip_address="1.2.3.4", request_id="rid")

    # ------------------------------------------------------------------
    # change_password
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_change_password_happy_path_updates_and_clears_cache(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_redis: AsyncMock
    ) -> None:
        """Successful password change updates Supabase and deletes the me-cache key."""
        profile = _make_profile()
        auth_service.profile_repo.get_profile.return_value = profile
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(),
        )
        mock_http.patch.return_value = MagicMock(status_code=200)

        request = MagicMock()
        request.current_password = "old"
        request.new_password = "NewP@ss1!"
        current_user = _make_current_user()
        await auth_service.change_password(
            request, current_user, ip_address="1.2.3.4", request_id="rid"
        )
        deleted_keys = [c.args[0] for c in mock_redis.delete.call_args_list]
        assert f"user:{_USER_ID}:me" in deleted_keys

    @pytest.mark.asyncio
    async def test_change_password_brute_force_by_email_raises(
        self, auth_service: AuthService
    ) -> None:
        """Email brute-force guard triggers AuthenticationError before any Supabase call."""
        from app.core.exceptions import AuthenticationError

        auth_service.profile_repo.get_profile.return_value = _make_profile()
        auth_service.audit_repo.count_failed_attempts.side_effect = [5, 0]
        request = MagicMock()
        request.current_password = "wrong"
        request.new_password = "NewP@ss1!"
        with pytest.raises(AuthenticationError):
            await auth_service.change_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_change_password_wrong_current_password_logs_failed_attempt(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Wrong current password logs a failed attempt and raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        auth_service.profile_repo.get_profile.return_value = _make_profile()
        mock_http.post.return_value = MagicMock(
            status_code=401,
            json=lambda: {"error": "invalid_grant"},
        )
        request = MagicMock()
        request.current_password = "wrong"
        request.new_password = "NewP@ss1!"
        with pytest.raises(AuthenticationError):
            await auth_service.change_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )
        auth_service.audit_repo.log_login_attempt.assert_called_once()
        mock_db.commit.assert_called()

    # ------------------------------------------------------------------
    # admin_reset_user_password
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_admin_reset_password_happy_path_commits(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """Admin reset password updates Supabase and commits the DB transaction."""
        target_profile = _make_profile(school_id=_SCHOOL_ID)
        auth_service.profile_repo.get_profile.return_value = target_profile
        mock_http.patch.return_value = MagicMock(status_code=200)
        request = MagicMock()
        request.target_user_id = uuid.UUID(_USER_ID)
        request.new_password = "NewP@ss1!"
        await auth_service.admin_reset_user_password(
            request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
        )
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_admin_reset_password_target_not_found_raises(
        self, auth_service: AuthService
    ) -> None:
        """Missing target user raises ResourceNotFoundError."""
        from app.core.exceptions import ResourceNotFoundError

        auth_service.profile_repo.get_profile.return_value = None
        request = MagicMock()
        request.target_user_id = uuid.UUID(_USER_ID)
        request.new_password = "NewP@ss1!"
        with pytest.raises(ResourceNotFoundError):
            await auth_service.admin_reset_user_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_admin_reset_password_different_school_raises_permissions_error(
        self, auth_service: AuthService
    ) -> None:
        """Target user in a different school raises InsufficientPermissionsError."""
        from app.core.exceptions import InsufficientPermissionsError

        # Target belongs to school 999 but admin is in _SCHOOL_ID
        auth_service.profile_repo.get_profile.return_value = _make_profile(school_id=999)
        request = MagicMock()
        request.target_user_id = uuid.UUID(_USER_ID)
        request.new_password = "NewP@ss1!"
        with pytest.raises(InsufficientPermissionsError):
            await auth_service.admin_reset_user_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_admin_reset_password_deactivated_user_raises_invalid_data(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """Deactivated target raises InvalidDataError and writes Redis is_active flag."""
        from app.core.exceptions import InvalidDataError

        auth_service.profile_repo.get_profile.return_value = _make_profile(is_active=False)
        request = MagicMock()
        request.target_user_id = uuid.UUID(_USER_ID)
        request.new_password = "NewP@ss1!"
        with pytest.raises(InvalidDataError):
            await auth_service.admin_reset_user_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )
        set_calls = {c.args[0]: c.args[1] for c in mock_redis.set.call_args_list}
        assert f"user:{_USER_ID}:is_active" in set_calls
        assert set_calls[f"user:{_USER_ID}:is_active"] == "0"

    # ------------------------------------------------------------------
    # principal_signup
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_principal_signup_happy_path_returns_login_response_without_dummy_email(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """principal_signup creates the school, users, and returns LoginResponse with no dummy email."""
        school_mock = MagicMock()
        school_mock.school_id = _SCHOOL_ID
        auth_service.school_repo.create_school.return_value = school_mock

        mock_http.post.side_effect = [
            # _supabase_create_user — Admin API
            MagicMock(status_code=201, json=lambda: {"id": _USER_ID}),
            # _supabase_sign_in — login after creation
            MagicMock(
                status_code=200,
                json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
            ),
        ]

        admin_role = MagicMock()
        admin_role.role_id = 1
        auth_service.role_repo.get_role_by_name.return_value = admin_role

        from app.modules.auth.schemas import PrincipalSignupRequest

        req = PrincipalSignupRequest(
            username=_USERNAME,
            password="SecureP@ss1",
            first_name="Alice",
            last_name="Smith",
            phone_number=_PHONE,
            school_name="Test School",
            board="CBSE",
            address="123 Main St",
        )
        response = await auth_service.principal_signup(
            req, ip_address="1.2.3.4", request_id="rid"
        )
        assert response.user.username == _USERNAME
        assert response.user.role == "admin"
        assert "@acadion.internal" not in response.model_dump_json()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_principal_signup_supabase_fails_no_compensating_delete(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """If Supabase create-user fails, no compensating delete is attempted (user was never created)."""
        from app.core.exceptions import ExternalServiceError

        school_mock = MagicMock()
        school_mock.school_id = _SCHOOL_ID
        auth_service.school_repo.create_school.return_value = school_mock

        # First POST = create user → 500 failure
        mock_http.post.return_value = MagicMock(
            status_code=500, json=lambda: {}
        )

        from app.modules.auth.schemas import PrincipalSignupRequest

        req = PrincipalSignupRequest(
            username=_USERNAME,
            password="SecureP@ss1",
            first_name="Alice",
            last_name="Smith",
            phone_number=_PHONE,
            school_name="Test School",
            board="CBSE",
            address="123 Main St",
        )
        with pytest.raises(Exception):
            await auth_service.principal_signup(req, ip_address="1.2.3.4", request_id="rid")

        mock_db.rollback.assert_called_once()
        # delete should NOT have been called — Supabase user was never created
        mock_http.delete.assert_not_called()

    @pytest.mark.asyncio
    async def test_principal_signup_db_failure_after_supabase_triggers_compensating_delete(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """DB failure after Supabase user creation calls _supabase_delete_user as compensating action."""
        school_mock = MagicMock()
        school_mock.school_id = _SCHOOL_ID
        auth_service.school_repo.create_school.return_value = school_mock

        mock_http.post.return_value = MagicMock(
            status_code=201, json=lambda: {"id": _USER_ID}
        )
        # Simulate DB failure on profile create
        auth_service.profile_repo.create_profile.side_effect = Exception("DB is down")
        mock_http.delete.return_value = MagicMock(status_code=200)

        from app.modules.auth.schemas import PrincipalSignupRequest

        req = PrincipalSignupRequest(
            username=_USERNAME,
            password="SecureP@ss1",
            first_name="Alice",
            last_name="Smith",
            phone_number=_PHONE,
            school_name="Test School",
            board="CBSE",
            address="123 Main St",
        )
        with pytest.raises(Exception):
            await auth_service.principal_signup(req, ip_address="1.2.3.4", request_id="rid")

        mock_db.rollback.assert_called_once()
        mock_http.delete.assert_called_once()
        delete_url = mock_http.delete.call_args[0][0]
        assert _USER_ID in delete_url


# ===========================================================================
# TestProfileServiceDeactivation
# ===========================================================================


class TestProfileServiceDeactivation:
    """Unit tests for ProfileService deactivation/activation paths."""

    @pytest.mark.asyncio
    async def test_deactivate_profile_writes_redis_is_active_flag(
        self, profile_service: ProfileService, mock_redis: AsyncMock
    ) -> None:
        """deactivate_profile() writes user:{id}:is_active = '0' to Redis with TTL=3600."""
        uid = uuid.uuid4()
        profile = _make_profile()
        profile_service.profile_repo.get_profile.return_value = profile
        profile_service.profile_repo.deactivate_profile = AsyncMock()
        # Second get after deactivation returns the same mock
        profile_service.profile_repo.get_profile.side_effect = [profile, profile]
        profile_service.session = profile_service.session  # already AsyncMock

        current_user = _make_current_user()
        await profile_service.deactivate_profile(uid, current_user, ip_address="1.2.3.4")

        set_calls = {c.args[0]: (c.args[1], c.kwargs.get("ttl")) for c in mock_redis.set.call_args_list}
        key = f"user:{uid}:is_active"
        assert key in set_calls
        assert set_calls[key][0] == "0"
        assert set_calls[key][1] == 3600

    @pytest.mark.asyncio
    async def test_activate_profile_deletes_is_active_redis_key(
        self, profile_service: ProfileService, mock_redis: AsyncMock
    ) -> None:
        """activate_profile() deletes the user:{id}:is_active key so JWT is trusted again."""
        uid = uuid.uuid4()
        profile = _make_profile()
        profile_service.profile_repo.get_profile.return_value = profile
        profile_service.profile_repo.update_profile = AsyncMock(return_value=profile)

        current_user = _make_current_user()
        await profile_service.activate_profile(uid, current_user, ip_address="1.2.3.4")

        deleted_keys = [c.args[0] for c in mock_redis.delete.call_args_list]
        assert f"user:{uid}:is_active" in deleted_keys

    @pytest.mark.asyncio
    async def test_deactivate_and_revoke_writes_three_redis_ops(
        self, profile_service: ProfileService, mock_redis: AsyncMock
    ) -> None:
        """deactivate_and_revoke() writes is_active and deletes role_override and me cache."""
        uid = uuid.uuid4()
        profile_service.profile_repo.deactivate_and_revoke_all_roles = AsyncMock(
            return_value=True
        )
        current_user = _make_current_user()
        await profile_service.deactivate_and_revoke(uid, current_user, ip_address="1.2.3.4")

        set_calls = {c.args[0] for c in mock_redis.set.call_args_list}
        deleted_keys = {c.args[0] for c in mock_redis.delete.call_args_list}

        assert f"user:{uid}:is_active" in set_calls
        assert f"user:{uid}:role_override" in deleted_keys
        assert f"user:{uid}:me" in deleted_keys

    @pytest.mark.asyncio
    async def test_deactivate_and_revoke_commits_even_when_redis_set_fails(
        self, profile_service: ProfileService, mock_redis: AsyncMock
    ) -> None:
        """Redis failure in deactivate_and_revoke does not block DB commit (fail-open)."""
        uid = uuid.uuid4()
        profile_service.profile_repo.deactivate_and_revoke_all_roles = AsyncMock(
            return_value=True
        )
        # Simulate Redis set raising an exception
        mock_redis.set.side_effect = Exception("Redis connection refused")
        # delete should still work
        mock_redis.delete.return_value = True

        current_user = _make_current_user()
        # Should not raise — fail-open
        await profile_service.deactivate_and_revoke(uid, current_user, ip_address="1.2.3.4")
        profile_service.session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_deactivate_profile_db_commit_called_after_redis(
        self, profile_service: ProfileService, mock_redis: AsyncMock
    ) -> None:
        """DB commit is called after the Redis flag is written during deactivation."""
        uid = uuid.uuid4()
        profile = _make_profile()
        profile_service.profile_repo.get_profile.side_effect = [profile, profile]
        profile_service.profile_repo.deactivate_profile = AsyncMock()
        profile_service.profile_repo.update_profile = AsyncMock(return_value=profile)

        call_order: list[str] = []

        async def track_redis_set(*args, **kwargs):
            call_order.append("redis_set")
            return True

        async def track_db_commit():
            call_order.append("db_commit")

        mock_redis.set.side_effect = track_redis_set
        profile_service.session.commit.side_effect = track_db_commit

        current_user = _make_current_user()
        await profile_service.deactivate_profile(uid, current_user, ip_address="1.2.3.4")
        assert "redis_set" in call_order
        assert "db_commit" in call_order
        assert call_order.index("redis_set") < call_order.index("db_commit")


# ===========================================================================
# TestRedisClient
# ===========================================================================


class TestRedisClient:
    """Unit tests for RedisClient — mock the underlying aioredis.Redis object."""

    @pytest.fixture()
    def raw_redis(self) -> AsyncMock:
        """Mock of the underlying aioredis.Redis client."""
        return AsyncMock()

    @pytest.fixture()
    def redis_client(self, raw_redis: AsyncMock) -> RedisClient:
        """RedisClient wrapping the mocked aioredis client."""
        return RedisClient(raw_redis)

    # ------------------------------------------------------------------
    # getdel
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_getdel_returns_value_on_hit(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """getdel returns the stored value when the key exists."""
        raw_redis.getdel.return_value = "stored-value"
        result = await redis_client.getdel("some-key")
        assert result == "stored-value"

    @pytest.mark.asyncio
    async def test_getdel_returns_none_on_miss(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """getdel returns None when the key does not exist."""
        raw_redis.getdel.return_value = None
        result = await redis_client.getdel("missing-key")
        assert result is None

    @pytest.mark.asyncio
    async def test_getdel_returns_none_and_does_not_raise_on_exception(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """getdel swallows exceptions and returns None (fail-open)."""
        raw_redis.getdel.side_effect = Exception("Redis unavailable")
        result = await redis_client.getdel("any-key")
        assert result is None

    # ------------------------------------------------------------------
    # set with / without TTL
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_set_with_ttl_passes_ex_argument(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """set() with ttl passes ex=ttl to the underlying client."""
        await redis_client.set("mykey", "myval", ttl=60)
        raw_redis.set.assert_called_once_with("mykey", "myval", ex=60)

    @pytest.mark.asyncio
    async def test_set_without_ttl_does_not_pass_ex_argument(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """set() without ttl does NOT pass ex to the underlying client."""
        await redis_client.set("mykey", "myval")
        call_kwargs = raw_redis.set.call_args[1]
        assert "ex" not in call_kwargs

    # ------------------------------------------------------------------
    # get_json
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_json_returns_parsed_dict_on_hit(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """get_json returns a parsed dict when the key exists with valid JSON."""
        raw_redis.get.return_value = '{"key": "value", "num": 42}'
        result = await redis_client.get_json("some-key")
        assert result == {"key": "value", "num": 42}

    @pytest.mark.asyncio
    async def test_get_json_returns_none_on_miss(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """get_json returns None when the key does not exist."""
        raw_redis.get.return_value = None
        result = await redis_client.get_json("missing")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_json_returns_none_on_malformed_json(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """get_json returns None when the stored value is not valid JSON."""
        raw_redis.get.return_value = "{invalid-json"
        result = await redis_client.get_json("bad-key")
        assert result is None

    # ------------------------------------------------------------------
    # Exception safety — all methods return safe defaults, never raise
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_returns_none_on_exception(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """get() swallows exceptions and returns None."""
        raw_redis.get.side_effect = Exception("network error")
        result = await redis_client.get("key")
        assert result is None

    @pytest.mark.asyncio
    async def test_set_returns_false_on_exception(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """set() swallows exceptions and returns False."""
        raw_redis.set.side_effect = Exception("timeout")
        result = await redis_client.set("key", "val")
        assert result is False

    @pytest.mark.asyncio
    async def test_delete_returns_true_on_success(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """delete() returns True when the underlying call succeeds."""
        raw_redis.delete.return_value = 1
        result = await redis_client.delete("key")
        assert result is True

    @pytest.mark.asyncio
    async def test_delete_returns_false_on_exception(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """delete() swallows exceptions and returns False."""
        raw_redis.delete.side_effect = Exception("connection lost")
        result = await redis_client.delete("key")
        assert result is False

    @pytest.mark.asyncio
    async def test_incr_returns_none_on_exception(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """incr() swallows exceptions and returns None (OTPStore interprets as 0)."""
        raw_redis.incr.side_effect = Exception("Redis down")
        result = await redis_client.incr("counter")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_json_returns_none_on_exception(
        self, redis_client: RedisClient, raw_redis: AsyncMock
    ) -> None:
        """get_json() swallows exceptions and returns None."""
        raw_redis.get.side_effect = Exception("timeout")
        result = await redis_client.get_json("key")
        assert result is None

# ===========================================================================
# TestAuthServiceHelpers — direct tests for private infrastructure helpers
# ===========================================================================


class TestAuthServiceHelpers:
    """Tests for _utcnow, _set_user_active_state, _set_user_role_override."""

    def test_utcnow_returns_timezone_aware_datetime(
        self, auth_service: AuthService
    ) -> None:
        """_utcnow() must return a timezone-aware UTC datetime."""
        import datetime as _dt
        result = auth_service._utcnow()
        assert result.tzinfo is not None
        assert result.tzinfo == _dt.timezone.utc

    @pytest.mark.asyncio
    async def test_set_user_active_state_false_writes_zero_with_ttl(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """_set_user_active_state(False) writes '0' to user:{id}:is_active with TTL=3600."""
        await auth_service._set_user_active_state(_USER_ID, False)
        set_calls = {c.args[0]: (c.args[1], c.kwargs.get("ttl")) for c in mock_redis.set.call_args_list}
        key = f"user:{_USER_ID}:is_active"
        assert key in set_calls
        assert set_calls[key][0] == "0"
        assert set_calls[key][1] == 3600

    @pytest.mark.asyncio
    async def test_set_user_active_state_true_deletes_key(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """_set_user_active_state(True) deletes the is_active Redis key."""
        await auth_service._set_user_active_state(_USER_ID, True)
        deleted_keys = [c.args[0] for c in mock_redis.delete.call_args_list]
        assert f"user:{_USER_ID}:is_active" in deleted_keys
        mock_redis.set.assert_not_called()

    @pytest.mark.asyncio
    async def test_set_user_role_override_writes_role_with_ttl_7200(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """_set_user_role_override writes role to user:{id}:role_override with TTL=7200."""
        await auth_service._set_user_role_override(_USER_ID, "teacher")
        set_calls = {c.args[0]: (c.args[1], c.kwargs.get("ttl")) for c in mock_redis.set.call_args_list}
        key = f"user:{_USER_ID}:role_override"
        assert key in set_calls
        assert set_calls[key][0] == "teacher"
        assert set_calls[key][1] == 7200


# ===========================================================================
# TestSupabaseHelpers — private Supabase method error paths
# ===========================================================================


class TestSupabaseHelpers:
    """Tests for Supabase private helper error/edge paths not exercised by public methods."""

    # ------------------------------------------------------------------
    # _supabase_sign_in — network error
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_supabase_sign_in_network_error_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Network exception from httpx raises ExternalServiceError (not AuthenticationError)."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.side_effect = Exception("connection timeout")
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_sign_in("dummy@acadion.internal", "pass")

    # ------------------------------------------------------------------
    # _supabase_refresh — network error
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_supabase_refresh_network_error_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Network exception from httpx during refresh raises ExternalServiceError."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.side_effect = Exception("network unreachable")
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_refresh("refresh-token")

    # ------------------------------------------------------------------
    # _supabase_create_user — error paths
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_supabase_create_user_accepts_status_200(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """_supabase_create_user treats HTTP 200 as success (same as 201)."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"id": _USER_ID},
        )
        result = await auth_service._supabase_create_user(
            "dummy@acadion.internal", "pass", _SCHOOL_ID, "teacher"
        )
        assert result == _USER_ID

    @pytest.mark.asyncio
    async def test_supabase_create_user_4xx_raises_with_body_message(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """4xx response raises ExternalServiceError; error message from body is used."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.return_value = MagicMock(
            status_code=422,
            json=lambda: {"message": "Email already registered"},
        )
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_create_user(
                "dup@acadion.internal", "pass", _SCHOOL_ID, "teacher"
            )

    @pytest.mark.asyncio
    async def test_supabase_create_user_5xx_raises_with_empty_body(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """5xx response raises ExternalServiceError; body is empty dict (safe fallback)."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.return_value = MagicMock(
            status_code=500,
            json=lambda: {},
        )
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_create_user(
                "dummy@acadion.internal", "pass", _SCHOOL_ID, "admin"
            )

    @pytest.mark.asyncio
    async def test_supabase_create_user_network_error_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Network exception during user creation raises ExternalServiceError."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.side_effect = Exception("DNS failure")
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_create_user(
                "dummy@acadion.internal", "pass", _SCHOOL_ID, "admin"
            )

    # ------------------------------------------------------------------
    # _supabase_delete_user — network exception is silently swallowed
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_supabase_delete_user_swallows_network_exception(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """_supabase_delete_user never raises even if httpx fails — orphan risk is logged, not re-raised."""
        mock_http.delete.side_effect = Exception("connection dropped")
        # Must NOT raise
        await auth_service._supabase_delete_user(_USER_ID)

    # ------------------------------------------------------------------
    # _supabase_update_password — error paths
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_supabase_update_password_non_200_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Non-200/201 from Supabase patch raises ExternalServiceError."""
        from app.core.exceptions import ExternalServiceError

        mock_http.patch.return_value = MagicMock(status_code=403)
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_update_password(_USER_ID, "NewP@ss1!")

    @pytest.mark.asyncio
    async def test_supabase_update_password_network_error_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Network exception during password update raises ExternalServiceError."""
        from app.core.exceptions import ExternalServiceError

        mock_http.patch.side_effect = Exception("timeout")
        with pytest.raises(ExternalServiceError):
            await auth_service._supabase_update_password(_USER_ID, "NewP@ss1!")

    # ------------------------------------------------------------------
    # _supabase_sign_out — non-200 and network exceptions are warnings only
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_supabase_sign_out_non_200_does_not_raise(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Non-200 from sign-out endpoint is only a warning — does NOT raise."""
        mock_http.delete.return_value = MagicMock(status_code=404)
        # Must NOT raise
        await auth_service._supabase_sign_out(_USER_ID)

    @pytest.mark.asyncio
    async def test_supabase_sign_out_network_error_does_not_raise(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Network exception in sign-out is only a warning — logout still succeeds."""
        mock_http.delete.side_effect = Exception("Supabase unreachable")
        # Must NOT raise
        await auth_service._supabase_sign_out(_USER_ID)


# ===========================================================================
# TestLoginEdgeCases — additional login branches
# ===========================================================================


class TestLoginEdgeCases:
    """Edge cases in login() not covered by TestAuthService."""

    @pytest.mark.asyncio
    async def test_login_supabase_network_error_raises_external_service_error_without_logging_attempt(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """ExternalServiceError from Supabase propagates immediately without logging a failed attempt."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.side_effect = Exception("network failure")
        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        with pytest.raises(ExternalServiceError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        # Failed attempt must NOT be logged for infrastructure errors
        auth_service.audit_repo.log_login_attempt.assert_not_called()

    @pytest.mark.asyncio
    async def test_login_missing_user_id_in_supabase_response_raises(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Empty user_id in Supabase response raises AuthenticationError."""
        from app.core.exceptions import AuthenticationError

        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"access_token": "tok", "user": {"id": ""}},
        )
        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        with pytest.raises(AuthenticationError):
            await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")

    @pytest.mark.asyncio
    async def test_login_no_roles_returns_unknown_role(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Login with a user who has no assigned roles returns role='unknown'."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        p = _make_profile()
        p.user_roles = []
        auth_service.profile_repo.get_profile_with_roles.return_value = p

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        response = await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        assert response.user.role == "unknown"

    @pytest.mark.asyncio
    async def test_login_not_blocked_at_exactly_four_email_failures(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Exactly 4 email failures (below threshold of 5) must NOT block login."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        p = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        p.user_roles = [role_mock]
        auth_service.profile_repo.get_profile_with_roles.return_value = p
        # 4 email failures, 0 IP failures — under both thresholds
        auth_service.audit_repo.count_failed_attempts.side_effect = [4, 0]

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        response = await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        assert response.token.access_token == "access.token.here"

    @pytest.mark.asyncio
    async def test_login_not_blocked_at_exactly_nineteen_ip_failures(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Exactly 19 IP failures (below threshold of 20) must NOT block login."""
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        p = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        p.user_roles = [role_mock]
        auth_service.profile_repo.get_profile_with_roles.return_value = p
        # 0 email, 19 IP — under threshold
        auth_service.audit_repo.count_failed_attempts.side_effect = [0, 19]

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        response = await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")
        assert response.token.access_token == "access.token.here"


# ===========================================================================
# TestLogoutEdgeCases
# ===========================================================================


class TestLogoutEdgeCases:
    """Additional logout branches."""

    @pytest.mark.asyncio
    async def test_logout_supabase_non_200_does_not_prevent_commit(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Non-200 from Supabase sign-out is a warning only; logout still commits."""
        mock_http.delete.return_value = MagicMock(status_code=503)
        current_user = _make_current_user()
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_logout_supabase_network_error_does_not_prevent_commit(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """Supabase sign-out network failure is a warning; logout still commits."""
        mock_http.delete.side_effect = Exception("Supabase unreachable")
        current_user = _make_current_user()
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_logout_writes_audit_log_with_correct_action(
        self, auth_service: AuthService
    ) -> None:
        """logout() writes an audit log entry with action='LOGOUT'."""
        current_user = _make_current_user()
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")
        auth_service.audit_repo.log_action.assert_called_once()
        log_call = auth_service.audit_repo.log_action.call_args[0][0]
        assert log_call["action"] == "LOGOUT"
        assert log_call["user_id"] == _USER_ID


# ===========================================================================
# TestGetMeEdgeCases
# ===========================================================================


class TestGetMeEdgeCases:
    """Edge cases for get_me()."""

    @pytest.mark.asyncio
    async def test_get_me_no_roles_returns_unknown(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_me returns role='unknown' when user has no assigned roles."""
        mock_redis.get_json.return_value = None
        auth_service.profile_repo.get_profile.return_value = _make_profile()
        auth_service.role_repo.get_user_roles.return_value = []

        result = await auth_service.get_me(_make_current_user())
        assert result.role == "unknown"

    @pytest.mark.asyncio
    async def test_get_me_username_fallback_to_empty_string_when_none(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_me falls back to '' when profile.username is None (never exposes dummy email)."""
        mock_redis.get_json.return_value = None
        profile = _make_profile()
        profile.username = None
        auth_service.profile_repo.get_profile.return_value = profile
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        auth_service.role_repo.get_user_roles.return_value = [role_mock]

        result = await auth_service.get_me(_make_current_user())
        assert result.username == ""
        assert "@acadion.internal" not in result.username


# ===========================================================================
# TestRefreshTokenEdgeCases
# ===========================================================================


class TestRefreshTokenEdgeCases:

    @pytest.mark.asyncio
    async def test_refresh_token_network_error_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Network failure during token refresh raises ExternalServiceError."""
        from app.core.exceptions import ExternalServiceError

        mock_http.post.side_effect = Exception("connection reset")
        with pytest.raises(ExternalServiceError):
            await auth_service.refresh_token(RefreshRequest(refresh_token="old-token"))


# ===========================================================================
# TestForgotPasswordEdgeCases
# ===========================================================================


class TestForgotPasswordEdgeCases:

    @pytest.mark.asyncio
    async def test_forgot_password_always_returns_same_response_shape(
        self, auth_service: AuthService
    ) -> None:
        """All paths return ForgotPasswordResponse — same shape prevents user enumeration."""
        from app.modules.auth.schemas import ForgotPasswordResponse

        with (
            patch.object(auth_service.otp_store, "get_attempt_count", new=AsyncMock(return_value=0)),
            patch.object(auth_service.otp_store, "get_school_daily_count", new=AsyncMock(return_value=0)),
            patch.object(auth_service.otp_store, "get_global_daily_count", new=AsyncMock(return_value=0)),
        ):
            # Path 1: profile not found
            auth_service.profile_repo.get_profile_by_username.return_value = None
            req = ForgotPasswordRequest(username="ghost", school_id=_SCHOOL_ID)
            resp1 = await auth_service.forgot_password(req, ip_address="1.2.3.4")
            assert isinstance(resp1, ForgotPasswordResponse)

            # Path 2: rate limit hit
            with patch.object(auth_service.otp_store, "get_attempt_count", new=AsyncMock(return_value=999)):
                resp2 = await auth_service.forgot_password(req, ip_address="1.2.3.4")
            assert isinstance(resp2, ForgotPasswordResponse)

    @pytest.mark.asyncio
    async def test_forgot_password_otp_is_six_digit_zero_padded(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """Generated OTP is always a 6-character zero-padded numeric string."""
        otp_codes_stored: list[str] = []

        async def capture_store_otp(identifier: str, otp_code: str) -> None:
            otp_codes_stored.append(otp_code)

        with (
            patch.object(auth_service.otp_store, "get_attempt_count", new=AsyncMock(return_value=0)),
            patch.object(auth_service.otp_store, "get_school_daily_count", new=AsyncMock(return_value=0)),
            patch.object(auth_service.otp_store, "get_global_daily_count", new=AsyncMock(return_value=0)),
            patch.object(auth_service.otp_store, "store_otp", new=AsyncMock(side_effect=capture_store_otp)),
            patch.object(auth_service.otp_store, "increment_attempt_count", new=AsyncMock()),
            patch.object(auth_service.otp_store, "increment_school_daily_count", new=AsyncMock()),
            patch.object(auth_service.otp_store, "increment_global_daily_count", new=AsyncMock()),
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = _make_profile()
            auth_service.sms_client.send_otp.return_value = SMSSendResult(success=True, provider_ref="x")
            req = ForgotPasswordRequest(username=_USERNAME, school_id=_SCHOOL_ID)
            await auth_service.forgot_password(req, ip_address="1.2.3.4")

        assert len(otp_codes_stored) == 1
        otp = otp_codes_stored[0]
        assert len(otp) == 6
        assert otp.isdigit()


# ===========================================================================
# TestVerifyOTPEdgeCases
# ===========================================================================


class TestVerifyOTPEdgeCases:

    @pytest.mark.asyncio
    async def test_verify_otp_store_reset_token_receives_user_id_and_school_id(
        self, auth_service: AuthService
    ) -> None:
        """store_reset_token is called with a payload containing user_id and school_id."""
        stored_payloads: list[dict] = []

        async def capture_store(token: str, payload: dict) -> None:
            stored_payloads.append(payload)

        with (
            patch.object(auth_service.otp_store, "verify_otp", new=AsyncMock(return_value=True)),
            patch.object(auth_service.otp_store, "store_reset_token", new=AsyncMock(side_effect=capture_store)),
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = _make_profile()
            req = VerifyOTPRequest(username=_USERNAME, school_id=_SCHOOL_ID, otp_code="123456")
            result = await auth_service.verify_otp(req)

        assert len(stored_payloads) == 1
        payload = stored_payloads[0]
        assert "user_id" in payload
        assert payload["user_id"] == _USER_ID
        assert payload["school_id"] == _SCHOOL_ID

    @pytest.mark.asyncio
    async def test_verify_otp_response_expires_in_is_900_seconds(
        self, auth_service: AuthService
    ) -> None:
        """VerifyOTPResponse.expires_in_seconds is exactly 900 (15 min reset window)."""
        with (
            patch.object(auth_service.otp_store, "verify_otp", new=AsyncMock(return_value=True)),
            patch.object(auth_service.otp_store, "store_reset_token", new=AsyncMock()),
        ):
            auth_service.profile_repo.get_profile_by_username.return_value = _make_profile()
            req = VerifyOTPRequest(username=_USERNAME, school_id=_SCHOOL_ID, otp_code="123456")
            result = await auth_service.verify_otp(req)
        assert result.expires_in_seconds == 900


# ===========================================================================
# TestResetPasswordEdgeCases
# ===========================================================================


class TestResetPasswordEdgeCases:

    @pytest.mark.asyncio
    async def test_reset_password_supabase_failure_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """ExternalServiceError from Supabase during password update propagates."""
        from app.core.exceptions import ExternalServiceError

        with patch.object(
            auth_service.otp_store,
            "consume_reset_token",
            new=AsyncMock(return_value={"user_id": _USER_ID, "school_id": _SCHOOL_ID}),
        ):
            mock_http.patch.return_value = MagicMock(status_code=403)
            req = ResetPasswordRequest(reset_token="valid-token", new_password="NewP@ssw0rd")
            with pytest.raises(ExternalServiceError):
                await auth_service.reset_password(req, ip_address="1.2.3.4", request_id="rid")

    @pytest.mark.asyncio
    async def test_reset_password_writes_audit_with_correct_action(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """reset_password writes audit log with action='PASSWORD_RESET'."""
        with patch.object(
            auth_service.otp_store,
            "consume_reset_token",
            new=AsyncMock(return_value={"user_id": _USER_ID, "school_id": _SCHOOL_ID}),
        ):
            mock_http.patch.return_value = MagicMock(status_code=200)
            req = ResetPasswordRequest(reset_token="valid-token", new_password="NewP@ssw0rd")
            await auth_service.reset_password(req, ip_address="1.2.3.4", request_id="rid")

        auth_service.audit_repo.log_action.assert_called_once()
        log_call = auth_service.audit_repo.log_action.call_args[0][0]
        assert log_call["action"] == "PASSWORD_RESET"

    @pytest.mark.asyncio
    async def test_reset_password_non_dict_payload_extracts_user_id_as_str(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """When payload is a non-dict (e.g. raw string), user_id is str(payload) fallback."""
        with patch.object(
            auth_service.otp_store,
            "consume_reset_token",
            new=AsyncMock(return_value=_USER_ID),  # raw string, not dict
        ):
            mock_http.patch.return_value = MagicMock(status_code=200)
            req = ResetPasswordRequest(reset_token="valid-token", new_password="NewP@ssw0rd")
            # Should NOT raise; user_id extracted via str(payload)
            await auth_service.reset_password(req, ip_address="1.2.3.4", request_id="rid")
            patch_call_url = mock_http.patch.call_args[0][0]
            assert _USER_ID in patch_call_url


# ===========================================================================
# TestChangePasswordEdgeCases
# ===========================================================================


class TestChangePasswordEdgeCases:

    @pytest.mark.asyncio
    async def test_change_password_ip_brute_force_raises(
        self, auth_service: AuthService
    ) -> None:
        """IP brute-force guard (>=20) raises AuthenticationError in change_password."""
        from app.core.exceptions import AuthenticationError

        auth_service.profile_repo.get_profile.return_value = _make_profile()
        auth_service.audit_repo.count_failed_attempts.side_effect = [0, 20]  # 0 email, 20 IP
        request = MagicMock()
        request.current_password = "OldP@ss1"
        request.new_password = "NewP@ss1!"
        with pytest.raises(AuthenticationError):
            await auth_service.change_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_change_password_profile_not_found_raises_resource_not_found(
        self, auth_service: AuthService
    ) -> None:
        """Missing profile raises ResourceNotFoundError in change_password."""
        from app.core.exceptions import ResourceNotFoundError

        auth_service.profile_repo.get_profile.return_value = None
        request = MagicMock()
        request.current_password = "OldP@ss1"
        request.new_password = "NewP@ss1!"
        with pytest.raises(ResourceNotFoundError):
            await auth_service.change_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_change_password_calls_db_commit_on_success(
        self, auth_service: AuthService, mock_http: AsyncMock, mock_db: AsyncMock
    ) -> None:
        """change_password commits the DB session after successful password change."""
        auth_service.profile_repo.get_profile.return_value = _make_profile()
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(),
        )
        mock_http.patch.return_value = MagicMock(status_code=200)
        request = MagicMock()
        request.current_password = "OldP@ss1"
        request.new_password = "NewP@ss1!"
        await auth_service.change_password(
            request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
        )
        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    async def test_change_password_writes_audit_with_correct_action(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """change_password writes audit log with action='PASSWORD_CHANGED'."""
        auth_service.profile_repo.get_profile.return_value = _make_profile()
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(),
        )
        mock_http.patch.return_value = MagicMock(status_code=200)
        request = MagicMock()
        request.current_password = "OldP@ss1"
        request.new_password = "NewP@ss1!"
        await auth_service.change_password(
            request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
        )
        auth_service.audit_repo.log_action.assert_called_once()
        log_call = auth_service.audit_repo.log_action.call_args[0][0]
        assert log_call["action"] == "PASSWORD_CHANGED"


# ===========================================================================
# TestAdminResetPasswordEdgeCases
# ===========================================================================


class TestAdminResetPasswordEdgeCases:

    @pytest.mark.asyncio
    async def test_admin_reset_password_supabase_failure_raises_external_service_error(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """ExternalServiceError from Supabase during admin reset propagates."""
        from app.core.exceptions import ExternalServiceError

        auth_service.profile_repo.get_profile.return_value = _make_profile(school_id=_SCHOOL_ID)
        mock_http.patch.return_value = MagicMock(status_code=500)
        request = MagicMock()
        request.target_user_id = uuid.UUID(_USER_ID)
        request.new_password = "NewP@ss1!"
        with pytest.raises(ExternalServiceError):
            await auth_service.admin_reset_user_password(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_admin_reset_password_writes_audit_with_correct_action_and_new_data(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """admin_reset_user_password writes audit with action='ADMIN_PASSWORD_RESET' and target_user_id."""
        auth_service.profile_repo.get_profile.return_value = _make_profile(school_id=_SCHOOL_ID)
        mock_http.patch.return_value = MagicMock(status_code=200)
        request = MagicMock()
        request.target_user_id = uuid.UUID(_USER_ID)
        request.new_password = "NewP@ss1!"
        await auth_service.admin_reset_user_password(
            request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
        )
        auth_service.audit_repo.log_action.assert_called_once()
        log_call = auth_service.audit_repo.log_action.call_args[0][0]
        assert log_call["action"] == "ADMIN_PASSWORD_RESET"
        assert log_call["new_data"]["target_user_id"] == _USER_ID


# ===========================================================================
# TestPrincipalSignupEdgeCases
# ===========================================================================


class TestPrincipalSignupEdgeCases:

    def _make_signup_req(self):
        from app.modules.auth.schemas import PrincipalSignupRequest
        return PrincipalSignupRequest(
            username=_USERNAME,
            password="SecureP@ss1",
            first_name="Alice",
            last_name="Smith",
            phone_number=_PHONE,
            school_name="Test School",
            board="CBSE",
            address="123 Main St",
        )

    @pytest.mark.asyncio
    async def test_principal_signup_admin_role_not_found_triggers_rollback_and_compensating_delete(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """Missing admin role triggers InvalidDataError + rollback + Supabase compensating delete."""
        from app.core.exceptions import InvalidDataError

        school_mock = MagicMock()
        school_mock.school_id = _SCHOOL_ID
        auth_service.school_repo.create_school.return_value = school_mock
        mock_http.post.return_value = MagicMock(
            status_code=201, json=lambda: {"id": _USER_ID}
        )
        mock_http.delete.return_value = MagicMock(status_code=200)
        auth_service.role_repo.get_role_by_name.return_value = None  # role missing

        with pytest.raises(InvalidDataError):
            await auth_service.principal_signup(self._make_signup_req(), ip_address="1.2.3.4", request_id="rid")

        mock_db.rollback.assert_called_once()
        mock_http.delete.assert_called_once()
        assert _USER_ID in mock_http.delete.call_args[0][0]

    @pytest.mark.asyncio
    async def test_principal_signup_school_id_comes_from_created_school_not_hardcoded(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """school_id in response comes from school_repo.create_school, not any hardcoded value."""
        dynamic_school_id = 999
        school_mock = MagicMock()
        school_mock.school_id = dynamic_school_id
        auth_service.school_repo.create_school.return_value = school_mock

        mock_http.post.side_effect = [
            MagicMock(status_code=201, json=lambda: {"id": _USER_ID}),
            MagicMock(status_code=200, json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID)),
        ]
        admin_role = MagicMock()
        admin_role.role_id = 1
        auth_service.role_repo.get_role_by_name.return_value = admin_role

        response = await auth_service.principal_signup(self._make_signup_req(), ip_address="1.2.3.4", request_id="rid")
        assert response.user.school_id == dynamic_school_id

    @pytest.mark.asyncio
    async def test_principal_signup_executes_one_seed_query(
        self, auth_service: AuthService, mock_db: AsyncMock, mock_http: AsyncMock
    ) -> None:
        """principal_signup executes exactly 1 seed query (school_modules)."""
        school_mock = MagicMock()
        school_mock.school_id = _SCHOOL_ID
        auth_service.school_repo.create_school.return_value = school_mock

        mock_http.post.side_effect = [
            MagicMock(status_code=201, json=lambda: {"id": _USER_ID}),
            MagicMock(status_code=200, json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID)),
        ]
        admin_role = MagicMock()
        admin_role.role_id = 1
        auth_service.role_repo.get_role_by_name.return_value = admin_role

        await auth_service.principal_signup(self._make_signup_req(), ip_address="1.2.3.4", request_id="rid")
        assert mock_db.execute.call_count == 1


# ===========================================================================
# TestCreateSingleUser
# ===========================================================================


class TestCreateSingleUser:
    """Unit tests for create_single_user — entirely untested previously."""

    @pytest.mark.asyncio
    async def test_create_single_user_happy_path_calls_profile_service_and_commits(
        self, auth_service: AuthService, mock_db: AsyncMock
    ) -> None:
        """create_single_user delegates to ProfileService and commits the DB session."""
        from app.modules.core.schemas import CreateUserWithAuthRequest, ProfileResponse

        mock_result = MagicMock(spec=ProfileResponse)
        mock_result.user_id = uuid.UUID(_USER_ID)

        with patch(
            "app.modules.auth.services.auth_service.ProfileService"
        ) as MockProfileService:
            mock_ps_instance = AsyncMock()
            mock_ps_instance.create_user_with_auth.return_value = mock_result
            MockProfileService.return_value = mock_ps_instance

            request = MagicMock(spec=CreateUserWithAuthRequest)
            request.username = "newuser"
            request.role_name = "teacher"
            current_user = _make_current_user()

            result = await auth_service.create_single_user(
                request, current_user, ip_address="1.2.3.4", request_id="rid"
            )

        mock_ps_instance.create_user_with_auth.assert_called_once()
        mock_db.commit.assert_called_once()
        assert result == mock_result

    @pytest.mark.asyncio
    async def test_create_single_user_writes_audit_log(
        self, auth_service: AuthService, mock_db: AsyncMock
    ) -> None:
        """create_single_user writes audit with action='ADMIN_CREATE_USER'."""
        from app.modules.core.schemas import ProfileResponse

        mock_result = MagicMock(spec=ProfileResponse)
        mock_result.user_id = uuid.UUID(_USER_ID)

        with patch(
            "app.modules.auth.services.auth_service.ProfileService"
        ) as MockProfileService:
            mock_ps_instance = AsyncMock()
            mock_ps_instance.create_user_with_auth.return_value = mock_result
            MockProfileService.return_value = mock_ps_instance

            request = MagicMock()
            request.username = "newuser"
            request.role_name = "teacher"
            await auth_service.create_single_user(
                request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

        auth_service.audit_repo.log_action.assert_called_once()
        log_call = auth_service.audit_repo.log_action.call_args[0][0]
        assert log_call["action"] == "ADMIN_CREATE_USER"

    @pytest.mark.asyncio
    async def test_create_single_user_profile_service_failure_propagates(
        self, auth_service: AuthService
    ) -> None:
        """ProfileService.create_user_with_auth raising an exception propagates out."""
        from app.core.exceptions import InvalidDataError

        with patch(
            "app.modules.auth.services.auth_service.ProfileService"
        ) as MockProfileService:
            mock_ps_instance = AsyncMock()
            mock_ps_instance.create_user_with_auth.side_effect = InvalidDataError(
                message="Username already exists"
            )
            MockProfileService.return_value = mock_ps_instance

            request = MagicMock()
            request.username = "dup"
            request.role_name = "teacher"
            with pytest.raises(InvalidDataError):
                await auth_service.create_single_user(
                    request, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
                )


# ===========================================================================
# TestBulkImport
# ===========================================================================


class TestBulkImport:
    """Unit tests for start_bulk_import and get_bulk_import_status."""

    def _make_bulk_request(self, usernames: list[str] | None = None):
        from app.modules.core.schemas import BulkImportRequest

        if usernames is None:
            usernames = ["alice", "bob", "charlie"]

        records = []
        for uname in usernames:
            r = MagicMock()
            r.username = uname
            records.append(r)

        req = MagicMock(spec=BulkImportRequest)
        req.records = records
        req.model_dump.return_value = {"records": [{"username": u} for u in usernames]}
        return req

    # ------------------------------------------------------------------
    # start_bulk_import
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_bulk_import_duplicate_usernames_raises_invalid_data_error(
        self, auth_service: AuthService
    ) -> None:
        """Duplicate usernames in batch raise InvalidDataError before any Redis or scheduler call."""
        from app.core.exceptions import InvalidDataError

        req = self._make_bulk_request(usernames=["alice", "alice", "bob"])
        with pytest.raises(InvalidDataError):
            await auth_service.start_bulk_import(
                req, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

    @pytest.mark.asyncio
    async def test_bulk_import_scheduler_not_running_sets_redis_failed_and_raises(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """When scheduler is not running, Redis job status is set to 'failed' and ExternalServiceError raised."""
        from app.core.exceptions import ExternalServiceError

        req = self._make_bulk_request()
        mock_scheduler = MagicMock()
        mock_scheduler.running = False

        with patch("app.workers.scheduler.get_scheduler", return_value=mock_scheduler):
            with pytest.raises(ExternalServiceError):
                await auth_service.start_bulk_import(
                    req, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
                )

        # Verify Redis was set to failed status
        set_json_calls = mock_redis.set_json.call_args_list
        failed_calls = [c for c in set_json_calls if isinstance(c[0][1], dict) and c[0][1].get("status") == "failed"]
        assert len(failed_calls) >= 1

    @pytest.mark.asyncio
    async def test_bulk_import_scheduler_none_raises_external_service_error(
        self, auth_service: AuthService
    ) -> None:
        """When get_scheduler() returns None, ExternalServiceError is raised."""
        from app.core.exceptions import ExternalServiceError

        req = self._make_bulk_request()
        with patch("app.workers.scheduler.get_scheduler", return_value=None):
            with pytest.raises(ExternalServiceError):
                await auth_service.start_bulk_import(
                    req, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
                )

    @pytest.mark.asyncio
    async def test_bulk_import_happy_path_returns_pending_job_response(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """When scheduler is running, returns BulkImportJobResponse with status='pending'."""
        req = self._make_bulk_request()
        mock_scheduler = MagicMock()
        mock_scheduler.running = True
        mock_scheduler.add_job = MagicMock()

        with patch("app.workers.scheduler.get_scheduler", return_value=mock_scheduler):
            result = await auth_service.start_bulk_import(
                req, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
            )

        assert result.status == "pending"
        assert result.total == 3
        assert result.job_id is not None
        mock_scheduler.add_job.assert_called_once()

    @pytest.mark.asyncio
    async def test_bulk_import_scheduler_add_job_exception_sets_failed_and_raises(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """scheduler.add_job raising an exception sets Redis to 'failed' and raises ExternalServiceError."""
        from app.core.exceptions import ExternalServiceError

        req = self._make_bulk_request()
        mock_scheduler = MagicMock()
        mock_scheduler.running = True
        mock_scheduler.add_job = MagicMock(side_effect=Exception("scheduler internal error"))

        with patch("app.workers.scheduler.get_scheduler", return_value=mock_scheduler):
            with pytest.raises(ExternalServiceError):
                await auth_service.start_bulk_import(
                    req, _make_current_user(), ip_address="1.2.3.4", request_id="rid"
                )

        set_json_calls = mock_redis.set_json.call_args_list
        failed_calls = [c for c in set_json_calls if isinstance(c[0][1], dict) and c[0][1].get("status") == "failed"]
        assert len(failed_calls) >= 1

    # ------------------------------------------------------------------
    # get_bulk_import_status
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_bulk_import_status_happy_path_returns_status_response(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_bulk_import_status returns BulkImportStatusResponse when job exists and school matches."""
        job_id = str(uuid.uuid4())
        mock_redis.get_json.return_value = {
            "job_id": job_id,
            "school_id": _SCHOOL_ID,
            "status": "running",
            "total": 10,
            "processed": 5,
            "succeeded": 4,
            "failed": 1,
            "errors": [{"row_index": 2, "reason": "duplicate"}],
        }
        result = await auth_service.get_bulk_import_status(job_id, _make_current_user())
        assert result.job_id == job_id
        assert result.status == "running"
        assert result.total == 10
        assert result.succeeded == 4
        assert result.failed == 1
        assert len(result.errors) == 1

    @pytest.mark.asyncio
    async def test_get_bulk_import_status_job_not_found_raises_resource_not_found(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """Missing job in Redis raises ResourceNotFoundError."""
        from app.core.exceptions import ResourceNotFoundError

        mock_redis.get_json.return_value = None
        with pytest.raises(ResourceNotFoundError):
            await auth_service.get_bulk_import_status("nonexistent-job", _make_current_user())

    @pytest.mark.asyncio
    async def test_get_bulk_import_status_different_school_raises_permissions_error(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """Job belonging to a different school raises InsufficientPermissionsError."""
        from app.core.exceptions import InsufficientPermissionsError

        job_id = str(uuid.uuid4())
        mock_redis.get_json.return_value = {
            "job_id": job_id,
            "school_id": 9999,  # Different school
            "status": "completed",
            "total": 5,
        }
        # Current user is school _SCHOOL_ID=42, job belongs to 9999
        with pytest.raises(InsufficientPermissionsError):
            await auth_service.get_bulk_import_status(job_id, _make_current_user())


# ===========================================================================
# TestRedisClientExtended — missing RedisClient method coverage
# ===========================================================================


class TestRedisClientExtended:
    """Tests for RedisClient methods not covered in TestRedisClient."""

    @pytest.fixture()
    def raw_redis(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture()
    def redis_client(self, raw_redis: AsyncMock):
        from app.infrastructure.redis_client import RedisClient
        return RedisClient(raw_redis)

    # ------------------------------------------------------------------
    # set_json
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_set_json_serializes_and_stores(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """set_json serializes the dict to JSON and calls the underlying set."""
        raw_redis.set.return_value = True
        data = {"key": "value", "num": 42}
        result = await redis_client.set_json("mykey", data, ttl=60)
        assert result is True
        raw_redis.set.assert_called_once()
        # The stored value must be valid JSON
        stored_value = raw_redis.set.call_args[0][1]
        assert json.loads(stored_value) == data

    @pytest.mark.asyncio
    async def test_set_json_returns_false_on_exception(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """set_json swallows exceptions and returns False (fail-open)."""
        raw_redis.set.side_effect = Exception("Redis down")
        result = await redis_client.set_json("key", {"data": 1})
        assert result is False

    # ------------------------------------------------------------------
    # get_int
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_int_returns_parsed_int_on_hit(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """get_int returns an int when the key exists with a numeric string value."""
        raw_redis.get.return_value = "42"
        result = await redis_client.get_int("counter")
        assert result == 42

    @pytest.mark.asyncio
    async def test_get_int_returns_none_on_miss(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """get_int returns None when the Redis key does not exist."""
        raw_redis.get.return_value = None
        result = await redis_client.get_int("missing")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_int_returns_none_on_exception(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """get_int swallows exceptions and returns None (fail-open)."""
        raw_redis.get.side_effect = Exception("connection lost")
        result = await redis_client.get_int("key")
        assert result is None

    # ------------------------------------------------------------------
    # expire
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_expire_calls_underlying_expire(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """expire() calls the underlying redis expire with key and seconds."""
        raw_redis.expire.return_value = 1
        await redis_client.expire("mykey", 3600)
        raw_redis.expire.assert_called_once_with("mykey", 3600)

    @pytest.mark.asyncio
    async def test_expire_does_not_raise_on_exception(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """expire() swallows exceptions and does NOT raise (fail-open)."""
        raw_redis.expire.side_effect = Exception("Redis unavailable")
        # Must not raise
        await redis_client.expire("key", 60)

    # ------------------------------------------------------------------
    # ttl
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_ttl_returns_value_on_hit(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """ttl() returns the TTL integer when the key exists."""
        raw_redis.ttl.return_value = 250
        result = await redis_client.ttl("mykey")
        assert result == 250

    @pytest.mark.asyncio
    async def test_ttl_returns_safe_default_on_exception(
        self, redis_client, raw_redis: AsyncMock
    ) -> None:
        """ttl() swallows exceptions and returns a safe default (None or -2)."""
        raw_redis.ttl.side_effect = Exception("timeout")
        result = await redis_client.ttl("key")
        # Safe default: None or -2 (Redis convention for "key does not exist")
        assert result is None or result == -2


# ===========================================================================
# TestOTPStoreExtended — missing OTPStore method coverage
# ===========================================================================


class TestOTPStoreExtended:
    """Tests for OTPStore methods not covered in TestOTPStore."""

    # ------------------------------------------------------------------
    # store_reset_token
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_store_reset_token_persists_payload_as_json(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """store_reset_token serialises the payload to JSON and calls Redis.set with a positive TTL."""
        payload = {"user_id": _USER_ID, "school_id": _SCHOOL_ID}
        await otp_store.store_reset_token("some-token", payload)

        mock_redis.set.assert_called_once()
        args, kwargs = mock_redis.set.call_args
        stored_value = args[1]
        ttl = kwargs.get("ttl") or args[2]
        # Must be stored as JSON
        parsed = json.loads(stored_value)
        assert parsed == payload
        # Must have a positive TTL
        assert isinstance(ttl, int) and ttl > 0

    # ------------------------------------------------------------------
    # increment_global_daily_count
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_increment_global_daily_count_sets_ttl_only_on_first(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """expire() is called only when global counter reaches 1 (first increment)."""
        mock_redis.incr.return_value = 1
        await otp_store.increment_global_daily_count()
        mock_redis.expire.assert_called_once()

    @pytest.mark.asyncio
    async def test_increment_global_daily_count_skips_ttl_on_subsequent(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """expire() is NOT called when the global counter is already > 1."""
        mock_redis.incr.return_value = 10
        await otp_store.increment_global_daily_count()
        mock_redis.expire.assert_not_called()

    # ------------------------------------------------------------------
    # get_attempt_count — actual value
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_attempt_count_returns_actual_value_from_redis(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """get_attempt_count returns the actual integer when Redis has a value."""
        mock_redis.get_int.return_value = 3
        result = await otp_store.get_attempt_count(_PHONE)
        assert result == 3

    @pytest.mark.asyncio
    async def test_get_school_daily_count_returns_actual_value_from_redis(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """get_school_daily_count returns the actual integer when Redis has a value."""
        mock_redis.get_int.return_value = 47
        result = await otp_store.get_school_daily_count(_SCHOOL_ID)
        assert result == 47

    @pytest.mark.asyncio
    async def test_get_global_daily_count_returns_actual_value_from_redis(
        self, otp_store: OTPStore, mock_redis: AsyncMock
    ) -> None:
        """get_global_daily_count returns the actual integer when Redis has a value."""
        mock_redis.get_int.return_value = 1250
        result = await otp_store.get_global_daily_count()
        assert result == 1250


# ===========================================================================
# TestSecurityInvariants — cross-cutting architecture rules
# ===========================================================================


class TestSecurityInvariants:
    """
    Cross-cutting security and architecture invariants that must hold
    across all service methods.
    """

    @pytest.mark.asyncio
    async def test_audit_log_never_contains_dummy_email_in_new_data(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """Audit log new_data must never contain the @acadion.internal dummy email."""
        audit_records: list[dict] = []

        async def capture_audit(record: dict) -> None:
            audit_records.append(record)

        auth_service.audit_repo.log_action.side_effect = capture_audit

        # Trigger login audit
        mock_http.post.return_value = MagicMock(
            status_code=200,
            json=lambda: _make_supabase_sign_in_response(user_id=_USER_ID),
        )
        p = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        p.user_roles = [role_mock]
        auth_service.profile_repo.get_profile_with_roles.return_value = p

        request = LoginRequest(username=_USERNAME, password="TestP@ss123", school_id=_SCHOOL_ID)
        await auth_service.login(request, ip_address="1.2.3.4", request_id="rid")

        for record in audit_records:
            record_json = json.dumps(record, default=str)
            assert "@acadion.internal" not in record_json, (
                f"Dummy email leaked into audit record: {record_json}"
            )

    @pytest.mark.asyncio
    async def test_school_id_in_change_password_comes_from_current_user_not_request(
        self, auth_service: AuthService, mock_http: AsyncMock
    ) -> None:
        """change_password uses school_id from current_user JWT, never from request body."""
        audit_records: list[dict] = []

        async def capture_audit(record: dict) -> None:
            audit_records.append(record)

        auth_service.audit_repo.log_action.side_effect = capture_audit
        auth_service.profile_repo.get_profile.return_value = _make_profile()
        mock_http.post.return_value = MagicMock(
            status_code=200, json=lambda: _make_supabase_sign_in_response()
        )
        mock_http.patch.return_value = MagicMock(status_code=200)

        current_user = _make_current_user(school_id=_SCHOOL_ID)
        request = MagicMock()
        request.current_password = "OldP@ss1"
        request.new_password = "NewP@ss1!"
        # Request body has NO school_id field — service must NOT read it from there
        await auth_service.change_password(
            request, current_user, ip_address="1.2.3.4", request_id="rid"
        )

        for record in audit_records:
            if record.get("action") == "PASSWORD_CHANGED":
                assert record.get("school_id") == _SCHOOL_ID

    @pytest.mark.asyncio
    async def test_school_id_in_logout_comes_from_current_user(
        self, auth_service: AuthService
    ) -> None:
        """logout audit record has school_id from current_user, not from any other source."""
        audit_records: list[dict] = []

        async def capture_audit(record: dict) -> None:
            audit_records.append(record)

        auth_service.audit_repo.log_action.side_effect = capture_audit
        current_user = _make_current_user(school_id=_SCHOOL_ID)
        await auth_service.logout(current_user, ip_address="1.2.3.4", request_id="rid")

        assert len(audit_records) == 1
        assert audit_records[0]["school_id"] == _SCHOOL_ID

    @pytest.mark.asyncio
    async def test_get_me_school_id_comes_from_current_user_jwt(
        self, auth_service: AuthService, mock_redis: AsyncMock
    ) -> None:
        """get_me fetches profile using school_id from current_user JWT claim."""
        mock_redis.get_json.return_value = None
        auth_service.profile_repo.get_profile.return_value = _make_profile()
        role_mock = MagicMock()
        role_mock.role.role_name = "admin"
        auth_service.role_repo.get_user_roles.return_value = [role_mock]

        current_user = _make_current_user(school_id=_SCHOOL_ID)
        await auth_service.get_me(current_user)

        # get_profile must be called with school_id from JWT
        call_args = auth_service.profile_repo.get_profile.call_args
        assert _SCHOOL_ID in call_args[0] or call_args[0][1] == _SCHOOL_ID