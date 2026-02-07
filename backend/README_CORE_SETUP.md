# AcadionAI Backend — Core Setup Guide

> Step-by-step instructions for setting up the backend development environment.

---

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| **Python** | 3.11+ | Runtime |
| **pip** | latest | Package manager |
| **Git** | latest | Version control |
| **Supabase** account | — | PostgreSQL + Auth |
| **Upstash** account | — | Serverless Redis |
| **Google AI Studio** account | — | Gemini API key |
| **Cloudflare R2** bucket | — | File storage (optional for local dev) |

---

## 1. Clone & Create Virtual Environment

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # macOS / Linux
# .venv\Scripts\activate    # Windows
```

## 2. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

## 3. Configure Environment Variables

```bash
cp .env.example .env
```

Open `.env` and fill in **all** values. The critical ones:

| Variable | Where to find it |
|----------|------------------|
| `SUPABASE_URL` | Supabase Dashboard → Settings → API |
| `SUPABASE_ANON_KEY` | Supabase Dashboard → Settings → API → `anon` `public` |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase Dashboard → Settings → API → `service_role` |
| `SUPABASE_JWT_SECRET` | Supabase Dashboard → Settings → API → JWT Secret |
| `DATABASE_URL` | Supabase Dashboard → Settings → Database → Connection String (Transaction pooler, port 6543) |
| `REDIS_URL` | Upstash Console → Database details |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/app/apikey) |
| `R2_*` | Cloudflare Dashboard → R2 → API Tokens |

## 4. Generate Security Keys

```bash
# Fernet encryption key (for Aadhaar / PII):
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# HMAC signing secret:
python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the output into `ENCRYPTION_KEY` and `HMAC_SIGNING_SECRET` in your `.env`.

## 5. Run Database Migrations

```bash
alembic upgrade head
```

> **Note**: Migrations use `DATABASE_URL_MIGRATION` (port 5432, session mode).
> If not set, the app falls back to `DATABASE_URL`.

## 6. Start the Development Server

```bash
uvicorn app.main:app --reload --port 8000
```

## 7. Verify Everything Works

```bash
# Health check
curl http://localhost:8000/health
# Expected: {"status":"healthy","version":"1.0.0","environment":"development"}

# API docs (development only)
open http://localhost:8000/api/docs
```

---

## Environment-Specific Differences

| Setting | Development | Production |
|---------|-------------|------------|
| `APP_ENV` | `development` | `production` |
| `APP_DEBUG` | `true` | `false` |
| `LOG_LEVEL` | `DEBUG` | `INFO` |
| `SENTRY_DSN` | omit or blank | required |
| API docs (`/api/docs`) | enabled | disabled |
| CORS origins | `http://localhost:3000` | your frontend domain |

---

## Security Checklist (Before Going Live)

- [ ] `APP_DEBUG=false` in production
- [ ] `ENCRYPTION_KEY` is unique to production (not reused from dev)
- [ ] `HMAC_SIGNING_SECRET` is ≥ 32 characters, randomly generated
- [ ] `SUPABASE_JWT_SECRET` is ≥ 32 characters
- [ ] `SENTRY_DSN` is configured
- [ ] `ALLOWED_ORIGINS` is restricted to your frontend domain only
- [ ] `.env` is **not** committed to Git (check `.gitignore`)
- [ ] Database uses SSL (`sslmode=require` in the connection string)
- [ ] Redis uses TLS (`rediss://` protocol)

---

## Troubleshooting

### `ValidationError: SUPABASE_URL field required`
You're missing environment variables. Make sure you copied `.env.example` → `.env` and filled in all required values.

### `Database health-check failed on startup`
- Verify `DATABASE_URL` is correct (port 6543 for transaction pooler).
- Check Supabase dashboard for connection limits.
- Ensure your IP is allowed if using direct connections.

### `Redis health-check failed on startup`
- Verify `REDIS_URL` uses `rediss://` (TLS).
- Check Upstash console for the correct password and endpoint.

### `ModuleNotFoundError: No module named 'jose'`
Run `pip install -r requirements.txt` — you're missing the `python-jose` package.

### Logs are not JSON in production
Set `APP_ENV=production` — the JSON formatter only activates in production mode.

---

## Project Structure (Core)

```
app/core/
├── __init__.py        # Package init & exports
├── config.py          # Pydantic Settings — all env vars
├── constants.py       # Magic numbers, thresholds, cron schedules
├── exceptions.py      # Custom exception hierarchy
├── security.py        # JWT, Fernet encryption, HMAC signing
├── logging.py         # Structured JSON logging with context
└── events.py          # Startup / shutdown lifecycle handlers
```

Each file is documented with comprehensive docstrings. Read the module-level docstring at the top of each file for detailed explanations.
