# 🔍 Workers Package — Comprehensive Audit Report

> **Package**: `app/workers/`
> **Audit Date**: 2026-02-18
> **Auditor**: GitHub Copilot (AI-Assisted)
> **Purpose**: Complete technical reference for the background job scheduler and all worker tasks

---

## Table of Contents

1. [High-Level Overview](#1-high-level-overview)
2. [Scheduler Architecture](#2-scheduler-architecture)
3. [Job 1 — Monthly Quota Reset](#3-job-1--monthly-quota-reset)
4. [Job 2 — Key Rotation](#4-job-2--key-rotation)
5. [Job 3 — Usage Sync (Redis ↔ DB)](#5-job-3--usage-sync-redis--db)
6. [Job 4 — Partition Maintenance](#6-job-4--partition-maintenance)
7. [Job 5 — Nightly Report Generation](#7-job-5--nightly-report-generation)
8. [Infrastructure Dependencies](#8-infrastructure-dependencies)
9. [Cross-Cutting Concerns](#9-cross-cutting-concerns)
10. [Architecture & Risk Assessment](#10-architecture--risk-assessment)
11. [Scores, Gaps & Recommendations](#11-scores-gaps--recommendations)

---

## 1. High-Level Overview

### 1.1 Package Purpose

The workers package implements **scheduled background tasks** that run alongside the FastAPI web server. These are jobs for housekeeping, data integrity, and system maintenance — they run on cron schedules via APScheduler with PostgreSQL-backed persistence.

### 1.2 Quantitative Summary

| Metric                     | Count   |
| -------------------------- | ------- |
| **Worker Jobs**            | 5       |
| **Files**                  | 7 (5 jobs + scheduler + `__init__.py`) |
| **Total Lines**            | ~1,480  |
| **Redis Operations**       | 4 jobs (all except partition maintenance) |
| **DB Operations**          | 5 jobs (all use raw SQL)               |
| **Production-Ready Jobs**  | 4                                      |
| **Placeholder Jobs**       | 1 (`report_generation.py`)             |

### 1.3 File Layout

```
workers/
├── __init__.py                  # 51 lines  — Re-exports all workers + scheduler
├── scheduler.py                 # 300 lines — APScheduler setup, job registration, signals
├── key_rotation.py              # 280 lines — Rotate expired internal API keys
├── partition_maintenance.py     # 270 lines — Verify partition integrity (READ-ONLY)
├── quota_reset.py               # 261 lines — Monthly AI quota reset per school
├── report_generation.py         # 320 lines — Nightly AI reports (PLACEHOLDER)
└── usage_sync.py                # 230 lines — Sync Redis usage counters ↔ DB
```

### 1.4 Technology Stack

| Component           | Technology                          | Notes                                |
| ------------------- | ----------------------------------- | ------------------------------------ |
| Scheduler           | `APScheduler 4.x` (`AsyncIOScheduler`) | Async Python scheduler           |
| Job Store           | `SQLAlchemyJobStore` (PostgreSQL)   | Jobs persist across restarts         |
| Executor            | `AsyncIOExecutor`                   | Runs async functions directly        |
| Database Access     | `sqlalchemy.text()` (raw SQL)       | All jobs use raw SQL, not repository |
| Cache/Counters      | Redis (via `RedisClient`)           | Usage counters, config cache         |
| Timezone            | `UTC`                               | All timestamps in UTC                |
| Signal Handling     | `SIGTERM`, `SIGINT`                 | Graceful shutdown on Render          |

---

## 2. Scheduler Architecture

**File**: `scheduler.py` — 300 lines

### 2.1 Scheduler Configuration

```python
scheduler = AsyncIOScheduler(
    jobstores={"default": SQLAlchemyJobStore(url=sync_database_url)},
    executors={"default": AsyncIOExecutor()},
    job_defaults={
        "coalesce": True,         # Merge missed runs into one
        "max_instances": 3,       # Max parallel instances globally
        "misfire_grace_time": 300  # 5 min grace for late jobs
    },
    timezone=utc
)
```

### 2.2 Configuration Decisions Explained

| Setting             | Value   | Why                                                      |
| ------------------- | ------- | -------------------------------------------------------- |
| `coalesce=True`     | Default | If server was down for 2 hours, only run the job ONCE    |
| `max_instances=3`   | Global  | Prevents job pile-up if execution is slow                |
| `misfire_grace_time` | 300s   | Jobs delayed by ≤5 min still run; beyond that, skipped   |
| `SQLAlchemyJobStore`| PG     | Jobs survive server restarts (Render zero-downtime deploys) |
| `AsyncIOExecutor`   | Default | Runs async functions in the event loop (no thread pool)  |

### 2.3 Registered Jobs

| ID                             | Function                   | Schedule                    | Cron Expression               | max_instances |
| ------------------------------ | -------------------------- | --------------------------- | ----------------------------- | ------------- |
| `quota_reset_monthly`          | `reset_monthly_quotas`     | 1st of month, midnight UTC  | `CRON_RESET_MONTHLY_QUOTAS`   | 1             |
| `key_rotation_check`           | `rotate_expired_keys`      | 1st of quarter, 4 AM UTC    | `CRON_ROTATE_KEYS`            | 1             |
| `usage_sync_hourly`            | `sync_usage_to_database`   | Every hour, on the hour     | `CRON_SYNC_REDIS_TO_DB`       | 1             |
| `partition_maintenance_monthly`| `verify_partitions`        | 25th of month, 2 AM UTC     | `CRON_CREATE_PARTITIONS`      | 1             |
| `ai_reports_nightly`           | `generate_nightly_reports` | Daily, 2 AM UTC             | `CronTrigger(hour=2, minute=0)` | 1           |

### 2.4 Default Cron Values (from `app/core/constants.py`)

| Constant                    | Default Value       | Meaning                      |
| --------------------------- | ------------------- | ---------------------------- |
| `CRON_RESET_MONTHLY_QUOTAS` | `"0 0 1 * *"`       | Midnight, 1st of every month |
| `CRON_ROTATE_KEYS`          | `"0 4 1 */3 *"`     | 4 AM, 1st of every 3 months  |
| `CRON_SYNC_REDIS_TO_DB`     | `"0 * * * *"`       | Every hour on the hour       |
| `CRON_CREATE_PARTITIONS`    | `"0 2 25 * *"`      | 2 AM, 25th of every month    |

### 2.5 Lifecycle Integration

```
FastAPI Lifespan
    │
    ├── startup:
    │   ├── create_scheduler()
    │   ├── register_jobs(scheduler)
    │   ├── scheduler.start()
    │   └── _setup_signal_handlers()
    │
    └── shutdown:
        └── scheduler.shutdown(wait=True)  # Wait for running jobs to complete
```

### 2.6 Signal Handling (Render Deployments)

```
SIGTERM (deployment) ──┐
                       ├──► shutdown_scheduler() → scheduler.shutdown(wait=True) → sys.exit(0)
SIGINT  (Ctrl+C)     ──┘
```

- **Why**: Render sends `SIGTERM` on deployments. Without a handler, jobs are killed mid-execution.
- **Behavior**: Waits for currently running jobs to finish before exiting.

### 2.7 Job Status API

```python
get_job_status() → {
    "status": "running" | "stopped",
    "job_count": 5,
    "jobs": [
        {
            "id": "quota_reset_monthly",
            "name": "reset_monthly_quotas",
            "next_run_time": "2026-03-01T00:00:00+00:00",
            "trigger": "cron[month='*', day='1', hour='0', minute='0']"
        },
        ...
    ]
}
```

---

## 3. Job 1 — Monthly Quota Reset

**File**: `quota_reset.py` — 261 lines
**Schedule**: 1st of every month, midnight UTC
**Job ID**: `quota_reset_monthly`
**Redis Keys**: `school:{id}:ai_used_month`

### 3.1 Purpose

Resets every active school's AI usage counter to 0 at the start of each billing month. Archives the previous month's usage before reset.

### 3.2 Execution Flow

```
reset_monthly_quotas()
    │
    ▼
Step 1: Query all schools WHERE is_active=TRUE AND is_suspended=FALSE
    │
    ▼
Step 2: For each school:
    │
    ├── Idempotency Check:
    │   └── If billing_period_start is in the current month → SKIP (already reset)
    │
    ├── Step 2a: Read Redis counter
    │   └── GET school:{id}:ai_used_month → usage_count
    │
    ├── Step 2b: Archive to DB (_archive_usage)
    │   ├── UPDATE school_ai_quotas SET used_credits = :usage, last_reset_at = NOW()
    │   └── SKIP if usage_count == 0 (reduce audit noise)
    │
    ├── Step 2c: Reset Redis counter
    │   └── SET school:{id}:ai_used_month 0
    │
    ├── Step 2d: Update billing period (_update_billing_period)
    │   └── UPDATE school_ai_quotas SET
    │       billing_period_start = 1st of current month,
    │       billing_period_end = 1st of next month,
    │       used_credits = 0
    │
    └── Step 2e: COMMIT per school
            ├── On error → ROLLBACK → log error → CONTINUE to next school
            └── On success → log success
```

### 3.3 Idempotency

The job is **idempotent** — safe to run multiple times in the same month:

```python
# Check if billing_period_start is in current month
if existing_start.year == now.year and existing_start.month == now.month:
    logger.info(f"School {school_id} already reset for this month — skipping")
    continue
```

### 3.4 Error Handling

| Error Scenario               | Behavior                                      |
| ---------------------------- | --------------------------------------------- |
| School query fails           | Job aborts entirely (no schools to process)    |
| Individual school fails      | ROLLBACK → log error → continue to next school |
| Redis unavailable            | `0` fallback usage (may lose data)             |
| DB commit fails              | ROLLBACK → logged → other schools unaffected   |

### 3.5 Data Flow

```
Redis: school:{id}:ai_used_month  ──►  DB: school_ai_quotas.used_credits (archive)
                                       DB: school_ai_quotas.billing_period_start/end (reset)
Redis: school:{id}:ai_used_month  ──►  SET to 0 (reset)
```

---

## 4. Job 2 — Key Rotation

**File**: `key_rotation.py` — ~280 lines
**Schedule**: 1st of every quarter, 4 AM UTC
**Job ID**: `key_rotation_check`
**Redis Keys**: None (DB-only)

### 4.1 Purpose

Rotates internal service API keys that have passed their `rotation_due_date`. This is for **internal service-to-service** tokens only.

### 4.2 Key Rotation Scope

| Key Type              | Rotated? | Notes                                     |
| --------------------- | -------- | ----------------------------------------- |
| Internal service keys | ✅       | Auto-rotated when `rotation_due_date` passes |
| Supabase JWT secrets  | ❌       | Managed by Supabase (external)            |
| School Razorpay keys  | ❌       | Per-school, not system-managed            |
| OpenRouter API keys   | ❌       | Third-party, manual rotation              |
| Encryption keys       | ❌       | `FIELD_ENCRYPTION_KEY`, manual rotation   |

### 4.3 Execution Flow

```
rotate_expired_keys()
    │
    ▼
Step 1: Query service_api_keys
    WHERE is_active = TRUE
      AND key_type = 'internal'
      AND rotation_due_date <= NOW()
    │
    ▼
Step 2: For each expired key:
    │
    ├── Generate new key: secrets.token_urlsafe(64)  (86 chars)
    │
    ├── UPDATE service_api_keys SET
    │       previous_key = active_key,    (keep for grace period)
    │       active_key = new_key,
    │       last_rotated_at = NOW(),
    │       rotation_due_date = NOW() + KEY_ROTATION_INTERVAL_DAYS
    │
    └── COMMIT per key
            ├── On error → ROLLBACK → log → CONTINUE
            └── On success → log rotation event
```

### 4.4 Key Generation

```python
new_key = secrets.token_urlsafe(64)
# Output: 86-character URL-safe base64 string
# Entropy: 512 bits (cryptographically secure)
```

### 4.5 Grace Period

The `previous_key` field stores the old key after rotation. This allows:
- Services to continue authenticating with the old key during the transition
- Zero-downtime key rotation (no service interruption)

### 4.6 Warning Check

```python
check_rotation_warnings()
    # Finds keys where rotation_due_date is within 7 days
    # Logs WARNING for each approaching rotation
    # Can be used for admin dashboards / alerting
```

### 4.7 Missing Features

| Feature               | Status | Notes                                   |
| --------------------- | ------ | --------------------------------------- |
| Rotation execution    | ✅     | Fully implemented                       |
| Warning notifications | ✅     | `check_rotation_warnings()` implemented |
| Audit trail           | ❌     | `_log_key_rotation()` is TODO           |
| Grace period cleanup  | ❌     | `previous_key` never nullified          |
| Admin notification    | ❌     | No email/webhook on rotation            |

---

## 5. Job 3 — Usage Sync (Redis ↔ DB)

**File**: `usage_sync.py` — ~230 lines
**Schedule**: Every hour, on the hour
**Job ID**: `usage_sync_hourly`
**Redis Keys**: `school:{id}:ai_used_month`

### 5.1 Purpose

Synchronizes AI usage counters between **Redis** (fast increments) and **PostgreSQL** (persistent source of truth). Redis acts as the write-fast layer during normal operation; the DB is the durable record.

### 5.2 Source of Truth Rules

| Scenario                              | Authoritative Source | Action                       |
| ------------------------------------- | -------------------- | ---------------------------- |
| Redis > DB (normal: writes hit Redis) | **Redis**            | Update DB ← Redis value      |
| Redis < DB (Redis eviction/restart)   | **DB**               | Restore Redis ← DB value     |
| Redis key missing                     | **DB**               | Create Redis key ← DB value  |
| Redis == DB                           | Both agree           | No action needed             |

### 5.3 Execution Flow

```
sync_usage_to_database()
    │
    ▼
Step 1: Query all schools with AI quotas
    SELECT s.id, s.name, saq.used_credits
    FROM schools s
    LEFT JOIN school_ai_quotas saq ON s.id = saq.school_id
    WHERE s.is_active = TRUE AND s.is_suspended = FALSE
    │
    ▼
Step 2: For each school:
    │
    ├── GET Redis: school:{id}:ai_used_month → redis_usage
    │
    ├── Compare redis_usage vs db_usage (saq.used_credits)
    │
    ├── CASE: redis_usage > db_usage
    │   ├── UPDATE school_ai_quotas SET used_credits = :redis_usage
    │   └── Log: "DB updated from Redis" (Redis is authoritative — writes landed there first)
    │
    ├── CASE: redis_usage < db_usage
    │   ├── SET Redis: school:{id}:ai_used_month = db_usage
    │   └── Log: "Redis restored from DB" (Redis was evicted or restarted)
    │
    └── CASE: |redis - db| > DRIFT_THRESHOLD (10 credits)
        └── Log WARNING: "Large drift detected" (something unusual happened)
    │
    ▼
Step 3: COMMIT (batch — all schools in one transaction)
```

### 5.4 Drift Detection

```python
DRIFT_THRESHOLD = 10  # credits

if abs(redis_usage - db_usage) > DRIFT_THRESHOLD:
    logger.warning(
        f"Large usage drift for school {school_id}: "
        f"Redis={redis_usage}, DB={db_usage}, Drift={abs(redis_usage - db_usage)}"
    )
```

### 5.5 Error Handling

| Error Scenario               | Behavior                                         |
| ---------------------------- | ------------------------------------------------ |
| Redis unavailable            | Skip school, log warning, continue               |
| Individual school error      | Log error, continue to next school               |
| DB commit fails              | Entire batch rolls back (batch commit strategy)  |
| Redis GET returns None       | Treated as 0 usage; DB value restored to Redis   |

---

## 6. Job 4 — Partition Maintenance

**File**: `partition_maintenance.py` — ~270 lines
**Schedule**: 25th of every month, 2 AM UTC
**Job ID**: `partition_maintenance_monthly`
**Redis Keys**: None (DB-only)

### 6.1 Purpose

**READ-ONLY** verification of PostgreSQL table partition integrity. Checks for gaps in monthly partitions and identifies partitions past their retention period.

### 6.2 Partitioned Tables

| Table                         | Partition Key   | Retention (months) | Notes                      |
| ----------------------------- | --------------- | ------------------- | -------------------------- |
| `audit_logs`                  | `created_at`    | 12                  | Security/compliance logs   |
| `ai_usage_records`            | `created_at`    | 12                  | AI API call records        |
| `student_attendance`          | `date`          | 12                  | Daily attendance           |
| `transport_vehicle_tracking`  | `timestamp`     | 12                  | Vehicle GPS tracking       |

### 6.3 Execution Flow

```
verify_partitions()
    │
    ▼
For each of the 4 tables:
    │
    ├── Step 1: _list_partitions(table)
    │   └── Query pg_inherits system catalog for child tables
    │       SELECT child.relname
    │       FROM pg_inherits
    │       JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
    │       JOIN pg_class child ON pg_inherits.inhrelid = child.oid
    │       WHERE parent.relname = :table_name
    │
    ├── Step 2: _find_partition_gaps(partitions)
    │   └── Parse partition names (format: tablename_YYYY_MM)
    │       Find missing months in the sequence
    │       Log WARNING for each gap
    │
    └── Step 3: _find_old_partitions(partitions)
        └── Identify partitions older than PARTITION_RETENTION_MONTHS (12)
            Log INFO for each old partition candidate
```

### 6.4 What It Does vs. What It Doesn't

| Feature                  | Status  | Notes                                      |
| ------------------------ | ------- | ------------------------------------------ |
| List partitions          | ✅      | Queries `pg_inherits` system catalog       |
| Detect gaps              | ✅      | Finds missing months in YYYY_MM sequence   |
| Detect old partitions    | ✅      | Identifies partitions > 12 months old      |
| **Create partitions**    | ❌      | Does NOT auto-create missing partitions    |
| **Detach old partitions**| ⚠️ Manual | `detach_old_partitions()` exists but is NOT called automatically |
| **Drop/archive partitions** | ❌   | No implementation (TODO: export to S3/R2 before detach) |

### 6.5 Partition Naming Convention

```
{table_name}_{YYYY}_{MM}
Examples:
  audit_logs_2026_01
  audit_logs_2026_02
  ai_usage_records_2025_12
  student_attendance_2026_02
```

### 6.6 Manual Detach Function

```python
async def detach_old_partitions(db, table_name: str, partitions: list[str]):
    """
    Manual-use function — NOT auto-called by the scheduler.
    Uses: ALTER TABLE {parent} DETACH PARTITION {partition}
    
    TODO: Export partition data to S3/R2 before detaching.
    """
```

⚠️ **Risk**: If this function is never called and partitions grow unbounded, table performance degrades.

---

## 7. Job 5 — Nightly Report Generation

**File**: `report_generation.py` — 320 lines
**Schedule**: Daily, 2 AM UTC
**Job ID**: `ai_reports_nightly`
**Status**: ⚠️ **PLACEHOLDER IMPLEMENTATION**

### 7.1 Purpose

Generate AI-powered analytical reports for schools that have the `ai_features` module and `ai_reports` feature flag enabled.

### 7.2 What Is Implemented

| Component                | Status       | Notes                                     |
| ------------------------ | ------------ | ----------------------------------------- |
| School eligibility query | ✅ Complete   | 5-table JOIN: schools → school_modules → modules → school_feature_flags → feature_flags |
| Quota check              | ✅ Complete   | Verifies school has ≥ 100 credits remaining |
| Data gathering           | ✅ Complete   | Student count + 30-day avg attendance (raw SQL) |
| AI report generation     | ❌ PLACEHOLDER| Returns mock markdown string              |
| Report storage           | ❌ TODO       | No storage mechanism implemented          |

### 7.3 Execution Flow

```
generate_nightly_reports()
    │
    ▼
Step 1: Find eligible schools
    SELECT DISTINCT s.id, s.name
    FROM schools s
    JOIN school_modules sm ON s.id = sm.school_id
    JOIN modules m ON sm.module_id = m.id
    JOIN school_feature_flags sff ON s.id = sff.school_id
    JOIN feature_flags ff ON sff.flag_id = ff.id
    WHERE m.slug = 'ai_features' AND sm.is_enabled = TRUE
      AND ff.key = 'ai_reports' AND sff.is_enabled = TRUE
      AND s.is_active = TRUE AND s.is_suspended = FALSE
    │
    ▼
Step 2: For each eligible school (SEQUENTIAL — not parallel):
    │
    ├── Check quota: Redis GET school:{id}:ai_used_month
    │   └── If remaining < 100 credits → SKIP school
    │
    ├── Gather data: _gather_report_data(db, school_id)
    │   ├── Query 1: COUNT(*) FROM students WHERE school_id = :id
    │   └── Query 2: AVG(attendance) over last 30 days (raw SQL)
    │
    ├── Generate report: _generate_ai_report(data)
    │   └── ⚠️ RETURNS MOCK MARKDOWN — no actual AI call
    │       "# School Report\n## Summary\n- Students: {n}\n- Avg Attendance: {x}%"
    │
    └── Store report: _store_report(school_id, report)
        └── ⚠️ TODO — options listed:
            Option A: DB table (ai_generated_reports)
            Option B: R2 Object Storage (via storage_client.py)
```

### 7.4 Placeholder Code

```python
async def _generate_ai_report(data: dict) -> str:
    """
    PLACEHOLDER: Replace with actual AI service call.
    Should call OpenRouter API with gathered data.
    """
    return f"""
    # School Performance Report
    ## Summary
    - Total Students: {data.get('student_count', 0)}
    - 30-Day Avg Attendance: {data.get('avg_attendance', 0):.1f}%
    """

async def _store_report(school_id: int, report: str) -> None:
    """
    TODO: Implement report storage.
    Options:
    1. Store in ai_generated_reports table (DB)
    2. Upload to R2 object storage (via StorageClient)
    """
    pass
```

### 7.5 Sequential Processing Design Choice

Reports are processed **one school at a time** (not parallel) to:
- Avoid quota spikes (100 credits per report × N schools could exhaust quotas)
- Prevent API rate limiting on OpenRouter (when real AI calls are implemented)
- Allow early termination if credits run low

---

## 8. Infrastructure Dependencies

### 8.1 Redis Key Map (Used by Workers)

| Key Pattern                      | Job                  | Type    | TTL     | Notes                        |
| -------------------------------- | -------------------- | ------- | ------- | ---------------------------- |
| `school:{id}:ai_used_month`     | Quota Reset          | Counter | None    | Reset to 0 on month boundary |
| `school:{id}:ai_used_month`     | Usage Sync           | Counter | None    | Read + compare to DB         |
| `school:{id}:ai_used_month`     | Report Generation    | Counter | None    | Check remaining quota        |
| `school:{id}:config`            | (middleware)          | JSON    | 3600s   | Not directly used by workers |

### 8.2 Database Tables Accessed (Direct SQL)

| Table                      | Job(s)                           | Operations          |
| -------------------------- | -------------------------------- | ------------------- |
| `schools`                  | All jobs                         | SELECT (active schools) |
| `school_ai_quotas`         | Quota Reset, Usage Sync, Reports | SELECT, UPDATE      |
| `service_api_keys`         | Key Rotation                     | SELECT, UPDATE      |
| `school_modules`           | Report Generation                | SELECT (JOIN)       |
| `modules`                  | Report Generation                | SELECT (JOIN)       |
| `school_feature_flags`     | Report Generation                | SELECT (JOIN)       |
| `feature_flags`            | Report Generation                | SELECT (JOIN)       |
| `students`                 | Report Generation                | SELECT COUNT        |
| `student_attendance`       | Report Generation                | SELECT AVG          |
| `audit_logs`               | Partition Maintenance            | pg_inherits catalog |
| `ai_usage_records`         | Partition Maintenance            | pg_inherits catalog |
| `transport_vehicle_tracking`| Partition Maintenance           | pg_inherits catalog |
| `apscheduler_jobs`         | Scheduler                        | Internal (job store)|

### 8.3 Database Session Management

All workers create sessions via the shared `async_session_maker()`:

```python
from app.db.session import async_session_maker

async with async_session_maker() as db:
    # Execute raw SQL
    result = await db.execute(text("SELECT ..."))
    await db.commit()
```

⚠️ **No workers use the repository layer** — all database access is via `text()` raw SQL.

---

## 9. Cross-Cutting Concerns

### 9.1 Raw SQL Everywhere

**Every worker file** uses `sqlalchemy.text()` raw SQL instead of the repository layer:

| File                      | SQL Queries | Concern                                  |
| ------------------------- | ----------- | ---------------------------------------- |
| `key_rotation.py`         | 3           | Column name drift risk                   |
| `partition_maintenance.py`| 2           | System catalog queries — acceptable      |
| `quota_reset.py`          | 5           | Column name drift risk                   |
| `report_generation.py`    | 4           | Column name drift risk                   |
| `usage_sync.py`           | 3           | Column name drift risk                   |

**Why this matters**: If ORM models change column names (e.g., `enabled` → `is_enabled`), raw SQL won't fail at compile time — it will fail at runtime, only during the scheduled job execution window.

### 9.2 Error Handling Patterns

All workers follow the **per-school error isolation** pattern:

```python
for school in schools:
    try:
        # Process school
        await db.commit()
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed for school {school.id}: {e}")
        continue  # ← Don't abort the entire job
```

This ensures one school's failure doesn't prevent other schools from being processed.

### 9.3 Logging Standards

All workers use structured logging with consistent fields:

| Field        | Present In | Purpose                        |
| ------------ | ---------- | ------------------------------ |
| `school_id`  | All jobs   | Per-school identification      |
| `job_id`     | Scheduler  | APScheduler job identifier     |
| `duration_ms`| Some jobs  | Execution timing               |
| `error`      | All jobs   | Exception details on failure   |

### 9.4 Constants Used by Workers

| Constant                         | Value   | Used By                         |
| -------------------------------- | ------- | ------------------------------- |
| `KEY_ROTATION_INTERVAL_DAYS`     | `90`    | Key Rotation (next due date)    |
| `PARTITION_RETENTION_MONTHS`     | `12`    | Partition Maintenance           |
| `DRIFT_THRESHOLD`                | `10`    | Usage Sync (drift detection)    |
| `CRON_RESET_MONTHLY_QUOTAS`     | `"0 0 1 * *"` | Scheduler                 |
| `CRON_ROTATE_KEYS`              | `"0 4 1 */3 *"` | Scheduler               |
| `CRON_SYNC_REDIS_TO_DB`         | `"0 * * * *"` | Scheduler                 |
| `CRON_CREATE_PARTITIONS`        | `"0 2 25 * *"` | Scheduler                |

---

## 10. Architecture & Risk Assessment

### 10.1 Strengths

| Strength                          | Evidence                                           |
| --------------------------------- | -------------------------------------------------- |
| Persistent job store              | PostgreSQL-backed — jobs survive restarts           |
| Graceful shutdown                 | SIGTERM/SIGINT signal handlers for Render           |
| Idempotent design                 | Quota reset checks billing_period_start             |
| Per-school error isolation        | One school's failure doesn't block others           |
| Drift detection                   | Usage sync warns on large discrepancies             |
| Sequential AI processing          | Prevents quota spikes and rate limiting             |
| Coalesce on misfire               | Missed runs merge into one execution                |

### 10.2 Identified Risks

#### RISK 1: Report Generation is PLACEHOLDER (Severity: 🟢 LOW — Not operational yet)
- **Description**: `_generate_ai_report()` returns mock markdown. `_store_report()` is a no-op.
- **Impact**: The `ai_reports_nightly` job runs nightly but does nothing useful. It still queries the DB.
- **Mitigation**: Either disable the job in scheduler until implemented, or complete the implementation.

#### RISK 2: No Partition Auto-Creation (Severity: 🟠 HIGH)
- **Description**: `verify_partitions()` detects gaps but does NOT create missing partitions. There is no mechanism anywhere to auto-create next month's partitions.
- **Impact**: If partition creation relies on schema migrations only, inserting data for a month without a partition will fail with a PostgreSQL error.
- **Mitigation**: Add `_create_partition()` function that runs `CREATE TABLE ... PARTITION OF ... FOR VALUES FROM (...) TO (...)` for each upcoming month.

#### RISK 3: Raw SQL Column Name Drift (Severity: 🟡 MEDIUM)
- **Description**: All 5 worker files use `text()` raw SQL. Column names are hardcoded strings that are not validated against ORM models.
- **Impact**: ORM model changes (rename, remove column) won't cause compile-time errors — only runtime failures during scheduled job windows.
- **Mitigation**: Refactor to use repository layer, or at minimum, add integration tests that exercise the raw SQL queries.

#### RISK 4: Redis Failure During Quota Reset (Severity: 🟡 MEDIUM)
- **Description**: If Redis is down during `reset_monthly_quotas()`, the usage counter reads as 0. The job still resets the billing period, potentially losing usage data.
- **Impact**: Schools' actual usage for the month may not be archived correctly.
- **Mitigation**: If Redis is unreachable, skip the school entirely (don't archive 0 usage). Log an error and retry on next run.

#### RISK 5: No Alerting on Job Failures (Severity: 🟡 MEDIUM)
- **Description**: Job failures are logged but there's no alerting mechanism (email, Slack, PagerDuty).
- **Impact**: Failures may go unnoticed until they accumulate (e.g., quotas not reset for months).
- **Mitigation**: Add APScheduler event listeners for `EVENT_JOB_ERROR` and `EVENT_JOB_MISSED`. Send alerts.

#### RISK 6: `previous_key` Never Cleaned Up (Severity: 🟢 LOW)
- **Description**: In key rotation, `previous_key` is set to the old key but never nullified after the grace period.
- **Impact**: Stale keys persist indefinitely — minimal security risk but clutters the table.
- **Mitigation**: Add a cleanup step that nullifies `previous_key` for keys rotated > 24 hours ago.

#### RISK 7: Batch Commit in Usage Sync (Severity: 🟢 LOW)
- **Description**: `sync_usage_to_database()` commits all schools in one transaction. If the commit fails, ALL syncs are lost.
- **Impact**: A single school's error at commit time rolls back all other schools' updates.
- **Mitigation**: Switch to per-school commits (matching the pattern in other workers).

#### RISK 8: No Test Coverage (Severity: 🟡 MEDIUM)
- **Description**: No test files exist for any worker function.
- **Impact**: Regressions in critical jobs (quota reset, key rotation) go undetected until production.
- **Mitigation**: Write unit tests with mocked DB/Redis. Priority: `quota_reset.py` and `key_rotation.py`.

---

## 11. Scores, Gaps & Recommendations

### 11.1 Maturity Scores

| Dimension              | Score | Max | Pct  | Grade |
| ---------------------- | ----- | --- | ---- | ----- |
| Architecture Design    | 8     | 10  | 80%  | B+    |
| Reliability            | 7     | 10  | 70%  | B-    |
| Idempotency            | 8     | 10  | 80%  | B+    |
| Error Isolation        | 9     | 10  | 90%  | A     |
| Observability          | 7     | 10  | 70%  | B-    |
| Code Quality           | 6     | 10  | 60%  | C     |
| Completeness           | 5     | 10  | 50%  | D     |
| Test Coverage          | 0     | 10  | 0%   | F     |
| **OVERALL**            | **50** | **80** | **62.5%** | **C+** |

### 11.2 Recommendations

#### Immediate (Week 1)

1. **Add Partition Auto-Creation**
   - `verify_partitions()` should create partitions for the next 2 months if missing
   - `CREATE TABLE {table}_{YYYY}_{MM} PARTITION OF {table} FOR VALUES FROM (...) TO (...)`
   - This is the highest-risk gap — missing partitions cause INSERT failures

2. **Handle Redis Failure in Quota Reset**
   - If Redis is unreachable, skip the school (don't archive 0 usage)
   - Mark school for retry on next run

3. **Write Worker Tests**
   - No tests exist for any worker
   - Priority: `quota_reset.py` (idempotency logic), `usage_sync.py` (drift detection)
   - Mock `async_session_maker()` and `RedisClient` for unit tests

#### Short-Term (Week 2-3)

4. **Disable or Complete Report Generation**
   - Either remove `ai_reports_nightly` from scheduler (save DB queries)
   - Or implement `_generate_ai_report()` with OpenRouter API + `_store_report()` with DB/R2

5. **Add Job Failure Alerting**
   - APScheduler supports event listeners:
     ```python
     scheduler.add_listener(on_job_error, EVENT_JOB_ERROR | EVENT_JOB_MISSED)
     ```
   - Send alerts via existing communication module (email/webhook)

6. **Refactor Raw SQL to Repository Layer**
   - All workers use `text()` raw SQL — vulnerable to column name drift
   - Use existing `SchoolRepository`, `SettingsRepository`, etc.
   - Or at minimum, centralize SQL queries into constants for maintainability

#### Medium-Term (Week 3-4)

7. **Add Key Rotation Audit Trail**
   - Implement `_log_key_rotation()` to write to `audit_logs`
   - Required for compliance (who rotated what, when)

8. **Clean Up Stale `previous_key` Values**
   - Add a step in key rotation to NULL `previous_key` for keys last rotated > 24h ago

9. **Switch Usage Sync to Per-School Commits**
   - Current batch commit means one failure rolls back all
   - Match the per-school commit pattern used by `quota_reset.py`

10. **Add Execution Metrics**
    - Track job duration, schools processed, errors per run
    - Expose via `get_job_status()` or dedicated metrics endpoint

### 11.3 Job Schedule Timeline (Monthly View)

```
Day  1: ┬── 00:00 UTC  quota_reset_monthly (monthly)
        └── 04:00 UTC  key_rotation_check (quarterly: Jan, Apr, Jul, Oct)

Day  2-24: (hourly) usage_sync_hourly

Day 25: ── 02:00 UTC  partition_maintenance_monthly

Daily:  ── 02:00 UTC  ai_reports_nightly (PLACEHOLDER)

Every hour: ── usage_sync_hourly
```

### 11.4 Dependency Graph

```
                    ┌──────────────┐
                    │   Scheduler  │
                    │  (scheduler) │
                    └──────┬───────┘
                           │ registers
           ┌───────────────┼───────────────┬───────────────┬───────────────┐
           ▼               ▼               ▼               ▼               ▼
    ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
    │  Quota   │   │   Key    │   │  Usage   │   │Partition │   │  Report  │
    │  Reset   │   │ Rotation │   │   Sync   │   │  Maint.  │   │   Gen.   │
    └────┬─────┘   └────┬─────┘   └────┬─────┘   └────┬─────┘   └────┬─────┘
         │              │              │              │              │
    ┌────┼────┐    ┌────┘         ┌────┼────┐    ┌────┘         ┌────┼────┐
    ▼         ▼    ▼              ▼         ▼    ▼              ▼         ▼
  Redis      DB   DB            Redis      DB   DB           Redis      DB
  (GET/SET)  (rw) (rw)         (GET/SET)  (rw) (ro)         (GET)    (ro+TODO)
```

---

*This audit report was generated by analyzing every file in the workers package (~1,480 total lines across 7 files). All findings are based on the actual codebase as of the audit date.*
