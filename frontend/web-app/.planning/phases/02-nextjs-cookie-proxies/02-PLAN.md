---
wave: 1
depends_on: []
files_modified: ["src/app/api/auth/login/route.ts", "src/app/api/auth/refresh/route.ts"]
autonomous: true
---

# Phase 2: Next.js Proxy Routes & HttpOnly Caching - Plan

## 1. Login Cookie Proxy

<read_first>
- `src/app/api/auth/login/route.ts` (create)
</read_first>

<action>
Create `src/app/api/auth/login/route.ts`.
Extract `username`, `school_id`, and `password` from the incoming request body.
Forward a standard fetch `POST` request to `process.env.NEXT_PUBLIC_API_BASE_URL/auth/login`.
Catch and reflect any error statuses mapping (e.g. `400` or `401`) immediately.
On successful access validation:
1. Extract `<access_token>` and `<refresh_token>` from the JSON response.
2. Initialize `next/headers`' `cookies()` utility.
3. Call `.set()` for `access_token` and `refresh_token` marking them exclusively `httpOnly: true`, `path: '/'`, `secure: process.env.NODE_ENV === 'production'`.
Return a successful normalized HTTP Status (200 JSON status confirmation) avoiding leaking the raw tokens into the UI.
</action>

<acceptance_criteria>
- `src/app/api/auth/login/route.ts` handles POST methods.
- The external fetch maps the required parameters properly.
- `cookies().set(...)` is explicitly utilized with `httpOnly` bounds.
</acceptance_criteria>

## 2. Refresh Cookie Masking

<read_first>
- `src/app/api/auth/refresh/route.ts` (create)
</read_first>

<action>
Create `src/app/api/auth/refresh/route.ts`.
Access existing tokens via `cookies().get('refresh_token')`. If missing, instantly throw a `401`.
Forward the token to the backend FastAPI refresh endpoint to acquire the new `access_token`.
On validation, re-hydrate the browser cookie via `cookies().set('access_token', ...)` matching exact `httpOnly` configurations.
Return a valid HTTP `200` to satisfy the interceptor queue triggered originally by Phase 1 code logic.
</action>

<acceptance_criteria>
- `src/app/api/auth/refresh/route.ts` exists.
- The `refresh_token` cookie is queried dynamically avoiding raw payload extractions.
- Upon success, new keys are mapped safely back into the user browser.
</acceptance_criteria>
