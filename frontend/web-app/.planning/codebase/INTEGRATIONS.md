# Integrations Map

## Current Implementations
- **Mock Data Engine:** Since the backend is in development, the frontend completely intercepts external calls via synthetic Promise-based payloads located in `src/lib/mock-data/`. This covers Academics, Finance, HR, and Media domains.

## Target / Looming Integrations (via Integration Guide)
- **Authentication:** To be mapped via FastAPI endpoint (`/auth/login`). Must use `access_token` and HTTP interceptors. Supabase UI/SDK is explicitly banned on the frontend.
- **Caching:** The backend integrates Redis; the frontend must account for cached JWT properties and 5-minute local TTL loops.
- **Notifications:** OTP SMS via MSG91 for forgotten passwords. Fully backend-sided, frontend must correctly render status inputs (`otp_code`).
- **CDN:** Cloudflare R2 for storing assets, images, and static resources globally.
