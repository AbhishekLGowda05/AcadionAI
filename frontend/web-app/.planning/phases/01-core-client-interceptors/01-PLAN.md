---
wave: 1
depends_on: []
files_modified: ["src/lib/network/auth-client.ts"]
autonomous: true
---

# Phase 1: Core Client Interceptors - Plan

<user_prompt>
Implement Phase 1
</user_prompt>

## 1. Build Axios/Fetch Client Wrapper

<read_first>
- `src/lib/network/auth-client.ts` (create an empty file if not perfectly resolved)
- `src/lib/mock-data/` (ensure we don't accidentally link mock data inside the real networking layer)
</read_first>

<action>
Create `src/lib/network/auth-client.ts`.
Initialize an interceptor that hooks into all outbound requests safely.
Implement response interceptors handling `401 Unauthorized` states directly.
Upon a `401`:
1. Hit the proxy route `/api/auth/refresh` using standard fetch or axios mechanisms to trigger cookie re-hydration.
2. If refreshing succeeds, retry the original failed request.
3. If refreshing fails, force a global session purge or redirect the user to `/login` seamlessly.
Ensure that the interceptor architecture uses a Queue if multiple concurrent requests fire `401`s, so the refresh token is only fired once.
</action>

<acceptance_criteria>
- `src/lib/network/auth-client.ts` exists.
- The `authClient` instance exports methods handling `interceptors.response.use()`.
- Explicit `401` handling logic is visible, queueing failed requests.
- The system attempts to ping `/api/auth/refresh` on single 401s.
</acceptance_criteria>

<verification>
### must_haves
1. Authentication Interceptor handles 401 logic gracefully.
2. Token queueing mechanism resolves correctly avoiding race conditions.
</verification>
