Great set of questions. Let me answer the SMS/money question first, then give you the complete roadmap.

---

## SMS Costs, Providers, and Guardrails

**Yes, it costs money.** In India, the standard providers are:

**MSG91** — the most widely used by Indian startups (Zomato, Swiggy, Razorpay all used it at some point). Prepaid model. You load credits upfront. Transactional SMS (OTP) costs roughly ₹0.15–0.25 per SMS. 1000 OTPs = ₹150–250. They give you an API key from their dashboard. DLT registration is mandatory (TRAI regulation) — you register your sender ID and message template with a telecom operator through MSG91's portal. Takes 2-3 days.

**Twilio** — global, works in India, postpaid (monthly bill). More expensive per SMS (~$0.0075 = ~₹0.63/SMS). Better reliability and SDK support. Good for early stage before DLT registration is done because they handle some of it.

**Fast2SMS** — cheapest Indian option, prepaid, ~₹0.10/SMS, popular with bootstrapped startups. Less reliable than MSG91.

**My recommendation: MSG91 for production, Fast2SMS for development/testing.**

**DLT Registration is non-negotiable.** Since September 2021, TRAI requires all businesses sending commercial/transactional SMS in India to register on the DLT (Distributed Ledger Technology) platform. Without it, your SMS will be blocked by telecom operators. MSG91 walks you through this process. Budget 1 week for it.

**Guardrails to prevent runaway costs:**

Three layers — rate limiting per user, daily cap per school, and a global circuit breaker in Redis. Concretely:
- Max 3 OTP requests per phone number per hour (stored in Redis with TTL)
- Max 50 OTP SMS per school per day (Redis counter, reset at midnight)  
- Global daily SMS budget cap — if total SMS sent that day exceeds a configured threshold, stop sending and alert you
- OTP validity window of 10 minutes only — short window reduces replay abuse

**Where the API key goes in your env file** — add these:

```bash
# --- SMS Gateway (MSG91) ---
SMS_PROVIDER=msg91                        # msg91 | fast2sms | twilio
MSG91_API_KEY=your-msg91-api-key-here
MSG91_SENDER_ID=ACADIO                    # 6-char DLT registered sender ID
MSG91_TEMPLATE_ID=your-dlt-template-id   # DLT registered OTP template ID
SMS_OTP_EXPIRY_MINUTES=10
SMS_MAX_ATTEMPTS_PER_HOUR=3
SMS_MAX_PER_SCHOOL_PER_DAY=50
SMS_DAILY_BUDGET_CAP=500                  # Max SMS globally per day across all schools
```

The API key from MSG91 dashboard gets stored both in `.env` (for your own use) AND in the `service_api_keys` table encrypted (for per-school SMS keys if schools ever want their own sender ID). For now, platform-level key in `.env` is fine.

---

## Complete Build Roadmap

Now the full roadmap. I'll give you the exact file-by-file, step-by-step order with what each file contains. No shortcuts.

---

### Phase 0 — Prerequisites (Do These First)

**0.1 — Add env vars** to `.env` and `app/core/config.py`:
- All SMS vars above
- `SMS_PROVIDER`, `MSG91_API_KEY`, `MSG91_SENDER_ID`, `MSG91_TEMPLATE_ID`
- `OTP_EXPIRY_MINUTES=10`
- `BULK_IMPORT_BATCH_SIZE=10`
- `BULK_IMPORT_RATE_LIMIT_SECONDS=2`

**0.2 — Install dependencies** (add to `requirements.txt`):
- `httpx` — for async HTTP calls to SMS gateway (you likely have this already)
- No new auth deps needed — Supabase client already handles everything

---

### Phase 1 — Core Module Fixes (Fix Before Building Auth)

These are surgical fixes to existing files only.

**1.1 — `app/modules/core/schemas.py`**

Add these new schema classes:

- `CreateUserWithAuthRequest` — username, password, first_name, last_name, phone_number, role_name, gender (optional), date_of_birth (optional). This is the "create complete user across both systems" schema for the school admin use case.
- `BulkImportUserRecord` — same fields as above, representing one row in a bulk import
- `BulkImportRequest` — list of `BulkImportUserRecord`, plus `user_type` field (teacher | student | staff | parent)
- `BulkImportJobStatus` — job_id, status (pending/running/completed/failed), total, processed, succeeded, failed, errors (list of dicts with row number and reason)
- Update `CreateStaffRequest` — add `username` field and `initial_password` field (both required). Currently it takes `user_id` which means the Supabase user must already exist. After the fix it will create the Supabase user itself.

**1.2 — `app/modules/core/repositories.py`**

No changes needed to existing methods. Add one new method to `ProfileRepository`:

- `get_profile_by_phone(phone_number, school_id)` — needed by the OTP forgot-password flow to look up a user by their phone number

**1.3 — `app/modules/core/services.py` — `ProfileService`**

Fix `create_staff_profile()` method. Currently it assumes the Supabase auth user already exists (it only creates the DB row). Change it to:
1. Accept `username` and `initial_password` in addition to current params
2. Construct dummy email: `f"{username}.{school_id}@acadion.internal"`
3. Call `supabase.auth.admin.create_user(email, password)` first
4. Use the returned UUID as `user_id` for all subsequent DB inserts
5. Wrap DB inserts in try/except with compensating `supabase.auth.admin.delete_user()` on failure

Add new method `create_user_with_auth()` — this is the clean public interface that the new auth endpoint will call. It takes `CreateUserWithAuthRequest` plus `current_user` context, does the full atomic create, and returns `ProfileResponse`.

**1.4 — `app/modules/core/api.py` (your existing file)**

- Update `create_staff_profile` endpoint to use the fixed service method
- Update `POST /profiles` to add a note in the docstring that this is for platform-team use only (user already exists in Supabase)
- Update `POST /profiles/bulk` same way
- No structural changes to existing endpoints — just the service underneath changes

---

### Phase 2 — SMS Infrastructure (New Shared Service)

This is new infrastructure that Auth will depend on.

**2.1 — Create `app/infrastructure/sms_client.py`**

A single async class `SMSClient` with:
- `__init__` reads provider, API key, sender ID, template ID from settings
- `send_otp(phone_number, otp_code)` — constructs the provider-specific HTTP request and sends it via `httpx.AsyncClient`
- Provider-specific implementations behind an internal method: MSG91 uses their Flow API (POST to `https://api.msg91.com/api/v5/flow`), Fast2SMS uses their route API
- Returns a dataclass `SMSSendResult(success: bool, message_id: str | None, error: str | None)`
- Logs every send attempt with masked phone number (last 4 digits visible only)

**2.2 — Update `app/infrastructure/__init__.py`**

Export `sms_client` singleton alongside `encryption_service` and `storage_client`.

**2.3 — Create `app/infrastructure/otp_store.py`**

A Redis-backed OTP store class with:
- `store_otp(identifier, otp_code, expiry_minutes)` — stores `otp:{identifier}` in Redis with TTL
- `verify_otp(identifier, otp_code)` — returns bool, deletes key on success (one-time use)
- `get_attempt_count(identifier)` — for rate limiting
- `increment_attempt_count(identifier)` — increments with 1-hour TTL
- `store_reset_token(token, user_id, expiry_minutes=15)` — stores the post-OTP reset token
- `consume_reset_token(token)` — returns `user_id` if valid, deletes it, returns None if invalid/expired

---

### Phase 3 — Auth Module (Build From Scratch)

**3.1 — Directory structure to create:**

```
app/modules/auth/
├── __init__.py
├── schemas/
│   └── auth_schemas.py
├── services/
│   └── auth_service.py
├── api/
│   └── auth_router.py
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_auth_service.py
    └── test_auth_api.py
```

**3.2 — `auth_schemas.py`** — Build all schemas here:

```
LoginRequest          username, school_id, password
TokenPair             access_token, refresh_token, token_type="bearer"
AuthUserInfo          user_id, school_id, display_name, first_name, last_name, 
                      roles, profile_picture_url
LoginResponse         tokens: TokenPair, user: AuthUserInfo
MeResponse            user_id, school_id, first_name, last_name, display_name,
                      profile_picture_url, roles, is_active
RefreshRequest        refresh_token
ForgotPasswordRequest username, school_id
                      (Note: NO email field — phone-based OTP flow)
VerifyOTPRequest      username, school_id, otp_code
ResetPasswordRequest  reset_token, new_password (min 8 chars)
ChangePasswordRequest new_password (min 8 chars)
PrincipalSignupRequest school_name, school_code, board, contact_phone,
                       admin_username, admin_password, admin_first_name,
                       admin_last_name
AdminResetPasswordRequest  target_user_id, new_password
BulkImportJobResponse job_id, status, message
BulkImportStatusResponse  (same as BulkImportJobStatus from Phase 1)
```

Critical invariant in all schemas: **no field named `email`, no field that could expose `@acadion.internal`**.

**3.3 — `auth_service.py`** — The core business logic. One class `AuthService` with these methods:

`__init__(db, redis, supabase_client, sms_client, otp_store)` — inject all dependencies

`login(request, ip_address)`:
1. Construct dummy email
2. Check brute force: query `login_attempts` table (you have this table) — if 5+ failures in 15 min for this email+IP, raise HTTP 429
3. Call `supabase.auth.sign_in_with_password(email, password)`
4. On failure: insert into `login_attempts` (success=False), raise HTTP 401 with generic message
5. On success: get `user_id` from response
6. Query `profiles` WHERE `user_id=? AND school_id=? AND is_active=true` — if missing/inactive: raise HTTP 403
7. Query roles for this user
8. Insert into `login_attempts` (success=True)
9. Update `profiles.last_login_at`
10. Write `LOGIN_SUCCESS` to `audit_logs`
11. Return `LoginResponse` — dummy email never appears

`logout(access_token, current_user)`:
1. Call `supabase.auth.admin.sign_out(user_id)` — this invalidates all sessions for the user
2. Write `LOGOUT` to `audit_logs`
3. Return 204

`get_me(current_user)`:
1. Check Redis cache `user:{user_id}:me` — return if hit
2. Query `profiles` + roles
3. Cache result with 300s TTL
4. Return `MeResponse`

`refresh_token(refresh_token_str)`:
1. Call `supabase.auth.refresh_session(refresh_token_str)`
2. Return new `TokenPair`
3. No audit log (high frequency, not a security event)

`forgot_password(username, school_id, ip_address)`:
1. Construct dummy email, look up `profiles` by constructing `user_id` lookup via Supabase user lookup OR query `profiles` by dummy email match (you'll need to store username or look up via Supabase admin)
2. **Actually**: query `profiles` WHERE school_id=? then cross-reference — or simpler: call `supabase.auth.admin.list_users()` filtered by email. But the cleanest approach: store `username` in the `profiles` table or derive it from `display_name`. For now, call Supabase admin `get_user_by_email(dummy_email)` to get the `user_id`, then query `profiles` for `phone_number`
3. If no phone on profile: raise HTTP 422 with message "No phone number on file — contact your administrator"
4. Check SMS rate limit in Redis — if exceeded: raise HTTP 429
5. Generate 6-digit OTP: `secrets.randbelow(900000) + 100000`
6. Store in Redis via `otp_store.store_otp(dummy_email, otp, 10)`
7. Increment attempt counter
8. Send SMS via `sms_client.send_otp(phone_number, otp)`
9. Always return HTTP 200 with generic message (never reveal if user exists)
10. Log `PASSWORD_RESET_REQUESTED` to `audit_logs`

`verify_otp(username, school_id, otp_code)`:
1. Construct dummy email
2. Call `otp_store.verify_otp(dummy_email, otp_code)` — returns bool
3. If False: raise HTTP 400 "Invalid or expired OTP"
4. Generate a cryptographically random reset token (`secrets.token_urlsafe(32)`)
5. Look up `user_id` via Supabase admin
6. Store `otp_store.store_reset_token(reset_token, user_id, expiry_minutes=15)`
7. Return `{"reset_token": reset_token}` — valid for 15 minutes, single use

`reset_password(reset_token, new_password)`:
1. Call `otp_store.consume_reset_token(reset_token)` — returns `user_id` or None
2. If None: raise HTTP 400 "Invalid or expired reset token"
3. Validate new password strength (min 8 chars, at least 1 digit)
4. Call `supabase.auth.admin.update_user_by_id(user_id, {"password": new_password})`
5. Log `PASSWORD_RESET_COMPLETED` to `audit_logs`
6. Return HTTP 200

`change_password(new_password, current_user, access_token)`:
1. Validate password strength
2. Call `supabase.auth.admin.update_user_by_id(current_user["user_id"], {"password": new_password})`
3. Log `PASSWORD_CHANGE` to `audit_logs`
4. Return HTTP 200

`admin_reset_user_password(target_user_id, new_password, current_user)`:
1. Verify `current_user` is admin in same school as `target_user_id`
2. Call `supabase.auth.admin.update_user_by_id(target_user_id, {"password": new_password})`
3. Log `ADMIN_PASSWORD_RESET` to `audit_logs`
4. Return HTTP 200

`principal_signup(request)`:
Full 5-step atomic sequence with compensating actions as described in your blueprint. No changes from original design.

`create_single_user(request, current_user)`:
1. Validate username uniqueness within school (query `profiles` via Supabase)
2. Construct dummy email
3. Create Supabase auth user
4. Begin DB transaction: create `profiles`, create `user_roles`, create `teachers`/`students` record based on role
5. Commit, or rollback + delete Supabase user on failure
6. Return created profile

`start_bulk_import(records, user_type, current_user)`:
1. Validate all records synchronously — return validation errors immediately if any row is malformed
2. Generate `job_id = secrets.token_urlsafe(16)`
3. Store job metadata in Redis: `bulk_import:{job_id}` = `{status: "pending", total: N, processed: 0, succeeded: 0, failed: 0, errors: [], school_id: X}`
4. Schedule background task via APScheduler `add_job(process_bulk_import, args=[job_id, records, user_type, school_id], id=job_id)`
5. Return `{"job_id": job_id, "status": "pending", "total": N}`

`get_bulk_import_status(job_id, current_user)`:
1. Read from Redis `bulk_import:{job_id}`
2. Validate school_id matches current_user (security check)
3. Return `BulkImportStatusResponse`

`_process_bulk_import(job_id, records, user_type, school_id)` (internal background function):
1. Update Redis status to "running"
2. Process in batches of `BULK_IMPORT_BATCH_SIZE` (10)
3. For each record: call `create_single_user` logic
4. After each batch: update Redis progress counters, sleep `BULK_IMPORT_RATE_LIMIT_SECONDS` (2s) to respect Supabase rate limits
5. On complete: update Redis status to "completed", set TTL of 24 hours on the job key

**3.4 — `auth_router.py`** — Wire all endpoints:

```
POST   /auth/login                           → No auth required
POST   /auth/logout                          → get_current_user required
GET    /auth/me                              → get_current_user required
POST   /auth/refresh                         → No auth required
POST   /auth/change-password                 → get_current_user required
POST   /auth/forgot-password                 → No auth required
POST   /auth/verify-otp                      → No auth required
POST   /auth/reset-password                  → No auth required
POST   /auth/principal-signup                → No auth required
POST   /auth/users/create                    → get_current_user + require_role(["admin"])
POST   /auth/users/bulk-import               → get_current_user + require_role(["admin"])
GET    /auth/users/bulk-import/{job_id}      → get_current_user + require_role(["admin"])
POST   /auth/admin/reset-user-password       → get_current_user + require_role(["admin"])
```

Rate limiting middleware specifically for auth endpoints: use your existing `RATE_LIMIT_AUTH_REQUESTS_PER_MINUTE=5` for login/forgot-password/verify-otp. Other endpoints use standard rate limits.

**3.5 — Wire into main router**

In `app/api/router.py`, add:
```python
from app.modules.auth.api.auth_router import router as auth_router
api_router.include_router(auth_router, prefix="/v1")
```

---

### Phase 4 — Tests

**4.1 — `conftest.py`**

Mock fixtures for: `mock_supabase_client`, `mock_sms_client`, `mock_otp_store`, `mock_redis`, `mock_db_session`, `mock_profile_repo`, `mock_audit_repo`

**4.2 — `test_auth_service.py`**

Tests for every service method covering: happy path, brute force lockout (5 failures), inactive user (403), wrong school (403), OTP expiry, OTP wrong code, reset token expiry, bulk import partial failure, bulk import Supabase failure with DB rollback verification

**4.3 — `test_auth_api.py`**

Integration tests for every endpoint covering: 200/201 happy paths, 401 bad credentials, 429 rate limited, 403 inactive/wrong school, 422 validation errors

---

### Phase 5 — Final Wiring and Config Checks

**5.1 — `app/core/config.py`**

Add all new settings fields with types and defaults:
```python
SMS_PROVIDER: str = "msg91"
MSG91_API_KEY: str = ""
MSG91_SENDER_ID: str = ""
MSG91_TEMPLATE_ID: str = ""
SMS_OTP_EXPIRY_MINUTES: int = 10
SMS_MAX_ATTEMPTS_PER_HOUR: int = 3
SMS_MAX_PER_SCHOOL_PER_DAY: int = 50
SMS_DAILY_BUDGET_CAP: int = 500
BULK_IMPORT_BATCH_SIZE: int = 10
BULK_IMPORT_RATE_LIMIT_SECONDS: int = 2
```

**5.2 — `app/infrastructure/__init__.py`**

Export `sms_client` singleton.

**5.3 — Supabase dashboard settings (do once manually):**
- Auth → Email: disable "Confirm email" toggle (since your dummy emails are not real inboxes, you don't want Supabase sending confirmation emails that go nowhere)
- Auth → Sessions: set refresh token rotation to enabled, set refresh token reuse interval to 10 seconds (prevents token reuse attacks)
- Auth → Rate limits: review and align with your backend's own rate limits

---

### Build Order Summary

```
Phase 0  →  env vars + config.py
Phase 1  →  Core module fixes (schemas → repositories → services → api.py)
Phase 2  →  SMS infrastructure (sms_client.py → otp_store.py → __init__.py)
Phase 3  →  Auth module (schemas → service → router → wire into main router)
Phase 4  →  Tests
Phase 5  →  Config checks + Supabase dashboard settings
```

Each phase is a clean dependency on the previous. You cannot build Phase 3 before Phase 2 (auth service depends on sms_client and otp_store). You cannot fix Phase 1 before Phase 0 (config.py needs the new settings). Follow the order exactly and you won't hit import errors or missing dependency surprises mid-build.