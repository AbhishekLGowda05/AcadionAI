"""
Application Constants — The Rule Book

All magic numbers, default TTLs, cost constants, threshold values, cron schedules,
and system-wide defaults defined in ONE place.  Import from here — never hard-code.

Naming convention: ALL_CAPS, grouped by category.
"""

from __future__ import annotations

# ======================================================================
# Cache TTL Values (seconds)
# ======================================================================
# Different data changes at different frequencies; optimise cache duration
# to balance freshness with performance.

CACHE_TTL_SCHOOL_CONFIG = 3600        # 1 hour — school settings change rarely
CACHE_TTL_USER_PROFILE = 1800         # 30 min — user info changes occasionally
CACHE_TTL_MODULE_SETTINGS = 3600      # 1 hour — module config changes rarely
CACHE_TTL_RATE_LIMIT_BUCKET = 60      # 1 min  — needs real-time accuracy
CACHE_TTL_AI_QUOTA = 300              # 5 min  — periodic check is sufficient
CACHE_TTL_STUDENT_LIST = 900          # 15 min — semi-static between enrolments

# ======================================================================
# AI Quota Defaults
# ======================================================================

DEFAULT_AI_CREDITS_MONTHLY = 1000          # Free-tier credit allocation
DEFAULT_AI_REQUESTS_PER_MINUTE = 5         # Per-school AI request throttle
DEFAULT_MONTHLY_LIMIT_USD = 100.00         # Max AI spend per school per month
AI_COST_SAFETY_MARGIN = 0.20              # 20 % buffer on cost estimates
# Why 20 %?  AI providers can vary in token counting; over-estimate to avoid surprise

# ======================================================================
# Alert Thresholds (percentages of quota)
# ======================================================================
# Progressive warning system — give schools advance notice.

USAGE_ALERT_THRESHOLD_PCT = 80            # Send email alert to admin
USAGE_WARNING_THRESHOLD_PCT = 90          # Escalate warning
USAGE_CRITICAL_THRESHOLD_PCT = 95         # Block new AI requests

# ======================================================================
# Rate Limiting
# ======================================================================
# Per-school limits protect multi-tenancy — one school cannot starve others.

RATE_LIMIT_WINDOW_SECONDS = 60            # 1-minute sliding window
RATE_LIMIT_MAX_REQUESTS = 100             # API requests per window (general)
RATE_LIMIT_MAX_AI_REQUESTS = 10           # AI requests per window (stricter)
RATE_LIMIT_MAX_FILE_UPLOADS = 20          # File uploads per minute
RATE_LIMIT_AUTH_MAX_REQUESTS = 5          # Auth endpoints per minute per IP

# ======================================================================
# Circuit Breaker (AI Spend Protection)
# ======================================================================
# Real-world scenario: bug causes infinite AI loop → breaker trips, prevents
# a runaway bill.

CIRCUIT_BREAKER_PANIC_THRESHOLD_USD = 50.0     # Trip if this $ spent in window
CIRCUIT_BREAKER_WINDOW_SECONDS = 300            # 5-minute rolling window
CIRCUIT_BREAKER_RECOVERY_SECONDS = 600          # 10-minute cool-down
CIRCUIT_BREAKER_FAILURE_THRESHOLD = 5           # Consecutive failures before open
CIRCUIT_BREAKER_SUCCESS_THRESHOLD = 3           # Consecutive successes to fully reset

# ======================================================================
# Pagination
# ======================================================================
# Maximum prevents denial-of-service (requesting millions of rows).

DEFAULT_PAGE_SIZE = 20
MIN_PAGE_SIZE = 1
MAX_PAGE_SIZE = 100

# ======================================================================
# File Upload Limits
# ======================================================================

MAX_FILE_SIZE_MB = 10                          # General file size cap
MAX_PROFILE_PICTURE_SIZE_MB = 2                # Smaller for profile photos
MAX_DOCUMENT_SIZE_MB = 10                      # PDFs, DOCX, etc.

ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({
    ".jpg", ".jpeg", ".png", ".webp",
})
ALLOWED_DOCUMENT_EXTENSIONS: frozenset[str] = frozenset({
    ".pdf", ".docx", ".xlsx", ".csv",
})
ALLOWED_MIME_TYPES: frozenset[str] = frozenset({
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/csv",
})

# ======================================================================
# Google Gemini AI Pricing (USD per 1 000 tokens)
# Source: https://ai.google.dev/pricing  —  Last verified: 2026-02-06
# Update this section whenever Google publishes new pricing.
# ======================================================================

GEMINI_FLASH_INPUT_COST_PER_1K = 0.000075      # gemini-2.0-flash-exp input
GEMINI_FLASH_OUTPUT_COST_PER_1K = 0.00030       # gemini-2.0-flash-exp output
GEMINI_PRO_INPUT_COST_PER_1K = 0.00125          # gemini-1.5-pro input
GEMINI_PRO_OUTPUT_COST_PER_1K = 0.00500         # gemini-1.5-pro output

# ======================================================================
# Database Partition Management
# ======================================================================
# Partitioned tables (audit_logs, ai_usage_records) need partitions pre-created.

PARTITION_RETENTION_MONTHS = 12                # Keep 12 months of history
PARTITION_PRE_CREATE_MONTHS = 3                # Create partitions 3 months ahead

# ======================================================================
# Audit & Compliance
# ======================================================================

AUDIT_LOG_RETENTION_DAYS = 365                 # 1 year — check local regulations
SESSION_TIMEOUT_MINUTES = 60                   # Inactive session expiry
PASSWORD_MIN_LENGTH = 8                        # Minimum password characters
PASSWORD_REQUIRE_UPPERCASE = True
PASSWORD_REQUIRE_DIGIT = True
PASSWORD_REQUIRE_SPECIAL = True

# ======================================================================
# HMAC Signature Validity
# ======================================================================

HMAC_SIGNATURE_MAX_AGE_SECONDS = 60            # Reject signatures older than 60 s

# ======================================================================
# Background Job Schedules (cron expressions for APScheduler)
# ======================================================================

CRON_SYNC_REDIS_TO_DB = "0 * * * *"            # Every hour at minute 0
CRON_RESET_MONTHLY_QUOTAS = "0 0 1 * *"        # 1st of month at midnight
CRON_CREATE_PARTITIONS = "0 2 25 * *"          # 25th at 02:00 — before month end
CRON_CLEANUP_SESSIONS = "0 3 * * *"            # Daily at 03:00
CRON_ROTATE_KEYS = "0 4 1 */3 *"              # Quarterly — 1st of Jan/Apr/Jul/Oct
CRON_PUC_SESSION_GENERATION = "0 1 * * *"      # Daily at 01:00 UTC — 1hr before cleanup

# ======================================================================
# Misc Defaults
# ======================================================================

MAX_RETRY_ATTEMPTS = 3                         # Generic external-service retries
RETRY_BACKOFF_SECONDS = 2                      # Base back-off between retries
HEALTH_CHECK_TIMEOUT_SECONDS = 5               # DB / Redis health-check timeout
STARTUP_CACHE_WARMUP_BATCH = 50                # Schools to pre-load per batch

# ======================================================================
# Security & Key Rotation
# ======================================================================

# How often (in days) the encryption keys should be automatically rotated
KEY_ROTATION_INTERVAL_DAYS = 30

# How many days before expiry should we warn admins?
KEY_EXPIRY_WARNING_DAYS = 7

# ======================================================================
# Canonical Role Registry  ← SINGLE SOURCE OF TRUTH
# ======================================================================
# All roles recognised by the application.  Every layer that checks or
# assigns roles (JWT claims, Redis overrides, middleware, dependencies,
# and routers) MUST use these exact strings.  Adding a new role requires
# only updating this set — no other file should hard-code role names.
#
# Role semantics (highest → lowest privilege):
#   super_admin  — platform-level operator (multi-tenant SaaS staff)
#   admin        — school principal / head administrator
#   accountant   — finance staff (fee collection, invoicing)
#   teacher      — classroom teacher
#   staff        — non-teaching school staff
#   student      — enrolled student (read-only parent/student portal)
#
# Finance routers use "admin" and "accountant".
# HR routers use "admin" and "super_admin".
# Student management uses "admin", "teacher", "staff", "super_admin".

ALLOWED_ROLES: frozenset[str] = frozenset({
    "super_admin",
    "admin",
    "accountant",
    "teacher",
    "staff",
    "student",
})