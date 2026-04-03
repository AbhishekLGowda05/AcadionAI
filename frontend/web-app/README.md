# AcadionAI Frontend

Production-oriented Next.js frontend for AcadionAI School ERP.

## Local Setup

```bash
pnpm install
pnpm dev
```

Open [http://localhost:3000](http://localhost:3000).

## Environment Variables

Create `.env.local`:

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
NEXT_PUBLIC_SCHOOL_ID=3
```

Rules:
- Keep all API base URL usage through `process.env.NEXT_PUBLIC_API_BASE_URL`.
- Keep school ID through `process.env.NEXT_PUBLIC_SCHOOL_ID`.
- Do not hardcode auth endpoints in components.

## Frontend Architecture

Core directories:
- `src/app`: routes and route-group layouts.
- `src/components`: UI and layout components.
- `src/lib/api`: API client, endpoint wrappers, error parsing, interceptors.
- `src/store`: Redux store and auth slice.
- `middleware.ts`: route-level access gate.

Auth flow:
1. Login calls `POST /auth/login`.
2. Access token stored in Redux memory.
3. Refresh token rotated via `POST /auth/refresh` in interceptor flow.
4. Protected requests use `Authorization: Bearer <access_token>`.
5. Logout calls `POST /auth/logout`, then clears client auth state.

## Toast Guide (shadcn style via Sonner)

Current setup:
- `sonner` package installed.
- Toaster mounted in root layout via `src/components/ui/sonner.tsx`.
- Position: bottom-right.
- Duration: 3 seconds.

Usage:

```ts
import { toast } from "sonner";

toast.info("loggin in");
toast.success("Logged in");
toast.error("Incorrect username or password.");
```

Guidelines:
- Use short, action-focused messages.
- Do not replace field-level validation with toasts.
- Keep success/error toasts at workflow boundaries (login/logout/save/delete).

## Auth Implementation Guide

Primary files:
- `src/lib/api/client.ts`
- `src/lib/api/auth.ts`
- `src/lib/api/types.ts`
- `src/lib/api/interceptors.ts`
- `src/store/auth/authSlice.ts`
- `src/components/auth/ProtectedRoute.tsx`
- `src/app/(auth)/login/page.tsx`

### 1) API wrappers
- Keep one function per endpoint.
- Keep wrappers thin (no business logic in wrapper).
- Return typed data only.

### 2) Auth state
- Store `accessToken` in memory only.
- Rotate and replace `refreshToken` on each refresh response.
- Keep `user` in store via `/auth/me`.

### 3) Interceptors
- Attach bearer token on protected paths.
- Queue concurrent 401 failures.
- Execute one refresh request; replay queued requests after success.
- Force logout when refresh fails.

### 4) Route protection
- Use middleware for high-level session signal (`acadion_session` cookie).
- Use client route guard for role checks and conditional rendering.

### 5) Error handling
- Parse API errors centrally.
- Map 422 `detail` errors to specific fields.
- Keep 401 messaging policy consistent with backend contract.

## Backend Request Guide

Use only the centralized API client:
- `apiClient` from `src/lib/api/client.ts`
- endpoint wrappers from `src/lib/api/*.ts`

Do:
- send typed payloads
- handle loading/error state in component or thunk
- keep request cancellation in mind for long-running pages

Do not:
- call `fetch` directly across random components for auth endpoints
- duplicate endpoint paths in UI components
- mix mock and real API data in same screen

## Remove Demo Mode and Move to Real Data

Current codebase still includes demo behaviors. Remove in this order:

1. Login page
- Remove demo buttons and `setAuthSession` demo token injection.
- Keep only real `loginThunk` path.

2. Route behavior
- Remove any query-based demo toasts (`?demo=1`) once onboarding UX is finalized.

3. Mock data replacement plan
- Replace `src/lib/mock-data/*` module-by-module.
- For each module, create:
  - `src/lib/api/<module>.ts` wrappers
  - `src/lib/api/<module>-types.ts`
  - page-level loading/error/empty states

4. Data ownership rule
- Components render data only.
- Hooks/thunks fetch and transform data.
- API layer owns endpoint details.

## Scaling Guide

### Code structure
- Keep domain-driven folders (`academics`, `finance`, `hr`, `media`).
- Co-locate page-specific components under route folders when appropriate.
- Keep cross-module shared components in `src/components/ui` and `src/components/layout`.

### State strategy
- Redux for auth/global app state.
- Prefer local component state for view-only transient UI.
- Introduce RTK Query or module-specific thunks when API volume increases.

### API discipline
- Use typed DTOs for all request/response contracts.
- Add a single response-normalization layer for inconsistent backend payloads.
- Keep retries and refresh logic centralized in interceptor layer.

### Quality and reliability
- Enforce `npx tsc --noEmit` and lint in CI.
- Add smoke tests for:
  - login success/failure
  - token refresh and retry
  - protected route redirect
  - logout state clear

### Performance
- Use route-level code splitting and dynamic imports for heavy charts/tables.
- Avoid over-fetching on page mount; fetch only route-critical data first.
- Cache stable reference data where safe.

### Security
- Never store access token in localStorage.
- Never expose service keys on frontend.
- Keep role checks both at backend (authoritative) and frontend (UX guard).

## Suggested Next Execution Plan

1. Remove all demo login/session paths.
2. Replace one domain from mock to real API end-to-end (recommended: `finance` first).
3. Add module service + DTO + page state pattern template, then replicate.
4. Add integration tests for auth and route guard.
5. Harden CI pipeline with mandatory typecheck/lint/test gates.
