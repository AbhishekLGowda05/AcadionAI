# Roadmap

**Phases: 6** | **Requirements mapped: 10**

## Phase 1: Core Client Interceptors
Goal: Build the base Axios/Fetch client wrapped with automated 401 token refresh loops representing secure external calls.
Requirements: AUTH-01, AUTH-02, AUTH-03
Success Criteria:
1. `auth-client.ts` acts as the single source for API calls.
2. Interceptor successfully proxies token refreshes.

## Phase 2: Next.js Proxy Routes & HttpOnly Caching
Goal: Map secure API endpoints using Next.js route handlers masking the external FastAPI endpoints so tokens exist strictly within encrypted `cookies()`.
Requirements: AUTH-04
Success Criteria:
1. Backend tokens are securely mapped to HttpOnly browser cookies.
2. Server components possess read access to cookies for rendering logic.

## Phase 3: Root Layout Identity Hydration
Goal: Modify the current generic Mock-dashboard layout to extract specific School mappings and Role metrics from the `GET /auth/me` loop natively.
Requirements: AUTH-08
Success Criteria:
1. Application header accurately pulls user identity natively upon load.

## Phase 4: Validated Login Interface
Goal: Construct the foundational portal for application entry verifying Username, School ID, and Passwords exclusively.
Requirements: AUTH-05
Success Criteria:
1. Form successfully submits structured payload and intercepts failures exactly matching backend schema constraints (e.g. 401s).

## Phase 5: Multi-Step Password Recovery
Goal: Provide users a UI loop corresponding strictly to the backend OTP requirements for password regeneration workflows.
Requirements: AUTH-06, AUTH-07
Success Criteria:
1. UI presents enumeration-safe alerts.
2. Correct mapping of `otp_code`.

## Phase 6: Admin Faculty Creation Tooling
Goal: Alter current Mock HR mechanisms replacing dummy tables with hooks routing into real REST mechanisms for single and bulk staff import structures.
Requirements: AUTH-09, AUTH-10
Success Criteria:
1. Individual REST mapping successful.
2. Bulk modal utilizes `setInterval` mapping against endpoint `job_id` checks reliably.
