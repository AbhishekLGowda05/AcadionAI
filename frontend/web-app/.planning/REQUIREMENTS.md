# Requirements

## Milestone v1.0 Requirements

### Core Network Layer
- [ ] **AUTH-01**: The system must intercept all outgoing requests to protected API endpoints, forcefully appending the `Bearer <access_token>`.
- [ ] **AUTH-02**: The system must intercept `401 Unauthorized` responses and silently trigger a token refresh operation (`/auth/refresh`) using the stored `refresh_token`, re-trying the failed request invisibly.
- [ ] **AUTH-03**: The system must purge all global active sessions and redirect users to `/login` if a token refresh payload explicitly fails.

### Security Mechanisms
- [ ] **AUTH-04**: The system must proxy all external backend token assignments directly into encrypted Next.js browser `HttpOnly` cookies. `localStorage` must not be used to parse access keys.

### Authentication Views
- [ ] **AUTH-05**: User can login utilizing explicit credentials: `Username`, `School ID`, and `Password`. (Email fields are strictly banned).
- [ ] **AUTH-06**: User can request a password reset via the UI, triggering a generic enumeration-safe response confirming OTP payload generation.
- [ ] **AUTH-07**: User can authenticate the physical `otp_code` and execute a `new_password` reset token workflow natively in the UI.

### Authorization & Utilities
- [ ] **AUTH-08**: Application layouts dynamically trigger an asynchronous `/auth/me` ping to safely define current tenant bounds (`school_id`) and active roles (`admin`, `teacher`, etc.).
- [ ] **AUTH-09**: An Administrator can create staff members singly via the UI.
- [ ] **AUTH-10**: An Administrator can start asynchronous bulk imports of staff utilizing interval polling mechanics bound strictly to `job_id` metrics until successful completion.

## Out of Scope
- Principal specific "School Setup" creation flows. The Guide explicitly outlines that School Creation relies on backend mechanisms.
- Features tailored to general Students or Parents within this Web Interface.
