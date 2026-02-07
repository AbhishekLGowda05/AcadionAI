# Database Layer — `app/db/`

## Overview

The `db/` package is the **data foundation** of AcadionAI. It owns exactly three responsibilities:

1. **Defining the base class and mixins** that every SQLAlchemy model in the system inherits from (`base.py`).
2. **Managing the async engine and session lifecycle** — creating, yielding, and tearing down database connections (`session.py`).
3. **Re-exporting the public surface** so the rest of the application imports from a single location (`__init__.py`).

Every repository, every service, every API endpoint that touches PostgreSQL ultimately flows through this package. Nothing in `db/` contains business logic — it is purely **infrastructure plumbing** that the layers above depend on.

---

## Architecture at a Glance

```
┌──────────────────────────────────────────────────────────┐
│                     API / Services                       │
│          (inject "db" via FastAPI Depends)                │
└────────────────────────┬─────────────────────────────────┘
                         │ get_db()
                         ▼
┌──────────────────────────────────────────────────────────┐
│                    session.py                             │
│   AsyncEngine  ←→  async_sessionmaker  ←→  AsyncSession  │
└────────────────────────┬─────────────────────────────────┘
                         │ engine connects to
                         ▼
┌──────────────────────────────────────────────────────────┐
│              Supabase PostgreSQL (asyncpg)                │
│         Transaction Pooler · Port 6543 · RLS             │
└──────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────┐
│                      base.py                             │
│   Base class + SchoolIsolatedMixin + TimestampMixin      │
│                + SoftDeleteMixin                         │
│     (inherited by every model in app/models/)            │
└──────────────────────────────────────────────────────────┘
```

---

## File-by-File Breakdown

---

### `base.py` — Model Foundation and Mixins

This file is the **single source of truth** for how every database table is defined. It does not create any tables by itself — it provides the building blocks that model files in `app/models/` will compose together.

#### The Naming Convention Dictionary

At the top of the file, a `NAMING_CONVENTION` dictionary is defined and attached to SQLAlchemy's `MetaData` object. This dictionary controls how PostgreSQL auto-generates names for indexes, unique constraints, check constraints, foreign keys, and primary keys.

**Why this exists:**

Without explicit naming conventions, SQLAlchemy lets PostgreSQL auto-generate constraint names, which produces unpredictable identifiers like `ix_abc123`. When you later need to write Alembic migrations that drop or alter a constraint, you have no reliable way to reference it. By enforcing a deterministic naming pattern, every constraint name is predictable and Alembic migrations can be auto-generated cleanly.

| Constraint Type      | Naming Pattern                          | Example                              |
| -------------------- | --------------------------------------- | ------------------------------------ |
| Index                | `ix_%(column_0_label)s`                 | `ix_users_email`                     |
| Unique Constraint    | `uq_%(table_name)s_%(column_0_name)s`   | `uq_users_email`                     |
| Check Constraint     | `ck_%(table_name)s_%(constraint_name)s`  | `ck_users_role_valid`                |
| Foreign Key          | `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s` | `fk_enrollments_student_id_students` |
| Primary Key          | `pk_%(table_name)s`                     | `pk_users`                           |

**Where this is used:** Every model that inherits from `Base` automatically inherits this metadata, so every table in the system follows these naming rules without any per-model configuration.

---

#### `Base` — The Declarative Base Class

`Base` is defined as a class that inherits from SQLAlchemy's `DeclarativeBase`. The `MetaData` object (carrying the naming convention above) is assigned to its `metadata` class attribute.

**What it does:**

- Acts as the **registry** that SQLAlchemy uses to track all models. When you define a model class that inherits from `Base`, SQLAlchemy automatically registers it and can generate the corresponding `CREATE TABLE` statement.
- Carries the naming convention metadata, so every model inherits consistent constraint naming.

**Why it exists:**

SQLAlchemy 2.0 requires exactly one `DeclarativeBase` subclass per application. All models must descend from it. This is that single class.

**Where it is used:**

Every model in `app/models/` inherits from `Base`, either directly or through the mixins described below. Alembic also imports `Base.metadata` to detect schema changes and generate migrations.

---

#### `SchoolIsolatedMixin` — Multi-Tenancy Enforcement

This mixin adds a single column — `school_id` (Integer, non-nullable, indexed) — to any model that includes it.

**What it does:**

- Declares a `school_id` column that stores the identifier of the school that owns that row.
- Marks the column as non-nullable, meaning every row **must** belong to a school. No orphan data is possible.
- Creates a database index on `school_id` for fast filtering.

**Why it exists:**

AcadionAI is a multi-tenant system serving 15 schools from a single database. The fundamental security guarantee is that **School A can never see School B's data**. This mixin is the structural enforcement of that guarantee at the database level.

Every query in every repository filters by `school_id`. The index ensures these filtered queries remain fast even as the database grows. Without this mixin, developers would need to manually add `school_id` to every model and hope they never forget — the mixin makes it automatic and consistent.

**Where it is used:**

Every model that stores school-specific data includes this mixin. That includes users, students, fee records, attendance, timetable entries, AI chat logs, and virtually every other table in the system. The only tables that might **not** use it are truly global tables (if any exist), such as a table of Indian states or board exam schedules.

**How it connects to the rest of the system:**

- The `school_id` value originates from the JWT token — specifically `app_metadata.school_id` — which is extracted by `dependencies/auth.py` during authentication.
- Every repository method receives this `school_id` and includes it in WHERE clauses.
- The middleware in `middleware/school_context.py` also sets `school_id` into the request state for logging and auditing purposes.

---

#### `TimestampMixin` — Automatic Audit Timestamps

This mixin adds two columns to any model that includes it:

| Column       | Type                        | Default               | On Update             |
| ------------ | --------------------------- | --------------------- | --------------------- |
| `created_at` | DateTime with timezone      | Database server time  | Never changes         |
| `updated_at` | DateTime with timezone      | Database server time  | Database server time  |

**What it does:**

- `created_at` is set **once** when the row is first inserted, using the database server's `now()` function. It never changes after that.
- `updated_at` is set on every insert **and** every update, also using the database server's `now()` function.

**Why it uses database server time (not Python time):**

If you use Python's `datetime.utcnow()`, the timestamp reflects when the Python code ran, which can differ from when the row was actually committed to the database — especially under high load or in long-running transactions. By using `func.now()` (which translates to PostgreSQL's `NOW()`), the timestamp is set at the exact moment the database processes the statement. This is the only reliable way to get consistent, auditable timestamps in a concurrent system.

**Why it exists:**

Every school ERP record needs to answer two questions: "When was this created?" and "When was it last changed?" Whether it is a fee payment, an attendance record, or a grade entry, the timestamps provide an audit trail that school administrators, accountants, and regulators depend on.

**Where it is used:**

Nearly every model in the system includes this mixin. It is rare for a table to not need timestamps.

---

#### `SoftDeleteMixin` — Non-Destructive Deletion

This mixin adds two columns:

| Column       | Type                        | Default   | Purpose                            |
| ------------ | --------------------------- | --------- | ---------------------------------- |
| `is_deleted` | Boolean, non-nullable       | `False`   | Flag indicating soft-deleted state |
| `deleted_at` | DateTime with timezone      | `None`    | When the deletion occurred         |

**What it does:**

- When a record needs to be "deleted," the application sets `is_deleted = True` and `deleted_at = now()` instead of running a SQL `DELETE` statement.
- The record remains in the database and can be recovered if needed.

**Why it exists:**

In a school ERP, hard-deleting records is dangerous:

- **Regulatory compliance**: Schools may need to retain student records, fee receipts, and attendance logs for years. A hard delete destroys evidence.
- **Accidental deletion recovery**: If an administrator accidentally deletes a student record, soft delete allows it to be restored.
- **Referential integrity**: If a student is deleted but their fee payments reference the student ID as a foreign key, a hard delete would either cascade (destroying financial records) or fail (violating the constraint). Soft delete avoids both problems.
- **Audit completeness**: The audit log can record "who deleted what and when" with the actual record still available for inspection.

**Where it is used:**

Models where deletion should be reversible and auditable include this mixin. Not every model needs it — for example, a temporary OTP record can be hard-deleted without concern. But students, teachers, fee structures, and similar core entities always use soft delete.

**How repositories interact with it:**

Every repository that works with soft-deletable models must add `.where(Model.is_deleted == False)` to its queries by default. The base repository pattern in `repositories/base.py` typically handles this so individual repositories do not need to remember.

---

### `session.py` — Engine and Session Lifecycle

This file manages the **connection to PostgreSQL**. It is responsible for creating the async engine, creating the session factory, and providing individual sessions to request handlers.

#### Module-Level State

Two module-level variables are declared at the top:

- `engine` — holds the `AsyncEngine` instance (or `None` before initialization).
- `AsyncSessionLocal` — holds the `async_sessionmaker` instance (or `None` before initialization).

**Why module-level state:**

The database engine is expensive to create — it establishes a connection pool, negotiates SSL, and validates the connection. It must be created **once** at application startup and reused for the entire lifetime of the process. Module-level variables are the simplest way to achieve this singleton-like behavior in Python without introducing unnecessary complexity.

---

#### `init_db()` — Engine and Session Factory Creation

**What it does:**

1. Reads the database URL from `settings.database_url`.
2. Creates an `AsyncEngine` using `create_async_engine` with these carefully chosen pool settings:
   - **pool_size = 5**: The number of persistent connections held open in the pool. Set to 5 because Render's starter plan has limited resources (0.5 CPU, 512 MB RAM) and Supabase's Transaction Pooler has its own connection limits.
   - **max_overflow = 5**: Up to 5 additional connections can be created beyond the pool size during traffic spikes. These extra connections are closed when no longer needed.
   - **pool_timeout = 30**: If all 10 connections (5 base + 5 overflow) are in use, a new request will wait up to 30 seconds for one to become available before raising a timeout error.
   - **pool_recycle = 300** (5 minutes): Connections older than 5 minutes are recycled. This prevents stale connections — which is critical when connecting through Supabase's Transaction Pooler, as pooler-side timeouts can silently kill idle connections.
   - **pool_pre_ping = True**: Before handing a connection to a request, SQLAlchemy sends a lightweight ping (essentially `SELECT 1`) to verify the connection is still alive. If it is dead, it is discarded and a fresh one is created. This adds minimal latency but prevents "connection closed" errors from reaching your application code.
   - **echo = False**: SQL statement logging is disabled in production. When debugging locally, this can be flipped to `True` to see every SQL query in the console.
3. Creates an `async_sessionmaker` bound to the engine, with `expire_on_commit = False`. This means that after a session commits, the objects loaded in that session retain their attribute values in memory rather than being marked as "expired" (which would trigger a lazy-load query on next access). This is important for async code because lazy loading requires a synchronous database call, which would block the event loop.
4. Runs a health check query (`SELECT 1`) to verify the database is actually reachable.
5. If the health check passes, logs success. If it fails, logs the error and **raises `SystemExit`** to terminate the application.

**Why it raises SystemExit on failure:**

If the database is unreachable at startup, the application cannot serve any meaningful requests. Starting up anyway would just produce a stream of 500 errors. Raising `SystemExit` ensures the process exits cleanly, which tells the hosting platform (Render) to attempt a restart.

**Where it is called:**

Called exactly once, by the `lifespan()` context manager in `core/events.py`, during application startup. It is never called again during the lifetime of the process.

---

#### `close_db()` — Graceful Engine Shutdown

**What it does:**

1. Calls `engine.dispose()`, which closes all connections in the pool and releases network resources.
2. Sets both `engine` and `AsyncSessionLocal` back to `None`.

**Why it resets to None:**

This prevents any code from accidentally using a disposed engine. If something tries to call `get_db()` after shutdown, the `None` check will raise a clear `RuntimeError` instead of a confusing low-level connection error.

**Where it is called:**

Called exactly once, by the `lifespan()` context manager in `core/events.py`, during application shutdown — specifically in the `finally` block, so it runs even if shutdown is triggered by an error.

---

#### `get_db()` — Per-Request Session Provider

**What it does:**

This is an **async generator** that yields a single `AsyncSession` for one request, then handles cleanup. The flow is:

1. **Guard check**: If `AsyncSessionLocal` is `None`, the engine was never initialized (or was already shut down). Raises `RuntimeError` immediately.
2. **Session creation**: Creates a new `AsyncSession` from the factory.
3. **Yield**: Hands the session to the request handler via FastAPI's `Depends()` mechanism.
4. **On success**: If the request handler completes without raising an exception, the session is **committed** — all changes made during the request are persisted to the database.
5. **On error**: If the request handler raises any exception, the session is **rolled back** — all changes are discarded, leaving the database in its prior state.
6. **Always**: The session is **closed**, returning the underlying connection back to the pool.

**Why commit-on-success / rollback-on-error:**

This pattern gives you **implicit transactions** — every request runs inside a single database transaction without the developer needing to manually call `commit()` or `rollback()`. If the request succeeds, the transaction commits atomically. If anything goes wrong, the transaction rolls back atomically. This prevents partial writes (for example, a fee being recorded but the receipt not being created).

**Why it is an async generator (not a regular function):**

FastAPI's dependency injection system requires generators for resources that need cleanup. The `yield` statement splits the function into "setup" (before yield) and "teardown" (after yield). A regular function could not provide this setup/teardown lifecycle.

**Where it is used:**

Every route handler and every repository that needs database access declares `db: AsyncSession = Depends(get_db)` in its function signature. FastAPI calls `get_db()`, runs the handler with the yielded session, and then lets the generator handle commit/rollback/close.

**Important note for developers building on top of this:**

You should **never** manually call `db.commit()` inside a route handler unless you have a specific reason (like a multi-step workflow where you need intermediate commits). The `get_db()` generator handles commit automatically. If you call `db.commit()` and then an error occurs later in the same request, the earlier commit cannot be rolled back.

---

#### `check_db_health()` — Liveness Probe

**What it does:**

1. Creates a temporary session from the session factory.
2. Executes `SELECT 1` against the database.
3. Returns `True` if the query succeeds, `False` if it fails for any reason.
4. Closes the temporary session regardless of outcome.

**Why it exists:**

This function is called by the `/health` endpoint (defined in `main.py`) to report whether the database is reachable. Render's health check system calls this endpoint periodically — if it returns unhealthy, Render can restart the service.

**Why it creates its own session:**

The health check needs to work independently of any active request. It cannot use `get_db()` because that is designed for FastAPI's dependency injection context. A standalone session ensures the health check does not interfere with ongoing transactions.

---

### `__init__.py` — Public API Surface

This file re-exports the symbols that the rest of the application needs:

| Symbol                | Source File   | Purpose                              |
| --------------------- | ------------- | ------------------------------------ |
| `Base`                | `base.py`     | Every model inherits from this       |
| `SchoolIsolatedMixin` | `base.py`     | Multi-tenancy column                 |
| `TimestampMixin`      | `base.py`     | created_at / updated_at columns      |
| `SoftDeleteMixin`     | `base.py`     | is_deleted / deleted_at columns      |
| `init_db`             | `session.py`  | Startup initialization               |
| `close_db`            | `session.py`  | Shutdown cleanup                     |
| `get_db`              | `session.py`  | Per-request session injection        |

**Why this exists:**

Instead of writing `from app.db.base import Base` and `from app.db.session import get_db` in every file, the rest of the application can write `from app.db import Base, get_db`. This creates a clean, stable public API — if internal file organization changes, the `__init__.py` re-exports can be updated without modifying every import across the codebase.

---

## How This Package Connects to the Rest of the System

### Startup and Shutdown (core/events.py)

The `lifespan()` context manager in `core/events.py` is the orchestrator:

1. **Startup**: Calls `init_db()` → engine and session factory are created → health check runs.
2. **Running**: The application serves requests, each receiving sessions from `get_db()`.
3. **Shutdown**: Calls `close_db()` → engine is disposed, connections are released.

### Request Flow

```
HTTP Request arrives
    │
    ├─ FastAPI resolves Depends(get_db)
    │       │
    │       ├─ get_db() creates AsyncSession from AsyncSessionLocal
    │       ├─ Yields session to route handler
    │       │
    │       ├─ Route handler uses session (via repository)
    │       │       │
    │       │       ├─ Repository queries filter by school_id (SchoolIsolatedMixin)
    │       │       ├─ Repository queries filter by is_deleted (SoftDeleteMixin)
    │       │       └─ New records automatically get created_at/updated_at (TimestampMixin)
    │       │
    │       ├─ On success → session.commit()
    │       ├─ On error   → session.rollback()
    │       └─ Always     → session.close()
    │
    └─ Response returned to client
```

### Alembic Migrations

Alembic (configured in `alembic/env.py`) imports `Base.metadata` to detect schema changes. When you add a new model to `app/models/`, Alembic compares the model definitions against the current database schema and generates migration scripts. The naming convention from `base.py` ensures all constraint names in migrations are deterministic.

---

## Key Design Decisions and Rationale

| Decision                             | Rationale                                                                                          |
| ------------------------------------ | -------------------------------------------------------------------------------------------------- |
| Mixins instead of a single fat base  | Not every model needs soft delete. Mixins let models opt in to only the columns they need.         |
| `func.now()` instead of Python time  | Database server time is authoritative in a concurrent system. Python time can drift.               |
| `pool_pre_ping = True`               | Supabase Transaction Pooler can silently close idle connections. Pre-ping detects and replaces them. |
| `pool_recycle = 300`                 | Five-minute recycle prevents stale connections from accumulating behind the pooler.                 |
| `expire_on_commit = False`           | Prevents lazy-load queries after commit, which would block the async event loop.                   |
| `SystemExit` on init failure         | If the database is unreachable, the app cannot function. Fail fast so the platform can restart.    |
| Module-level engine singleton        | Creating an engine is expensive. One instance per process, reused across all requests.             |
| `get_db()` auto-commits              | Developers should not manually manage transactions for simple CRUD. Reduces boilerplate and errors.|
| Explicit `__init__.py` re-exports    | Stable public API. Internal restructuring does not break importers.                                |

---

## For Developers Building on Top of This Package

When you create a new model in `app/models/`, follow this pattern:

1. **Import** `Base`, `SchoolIsolatedMixin`, `TimestampMixin`, and optionally `SoftDeleteMixin` from `app.db`.
2. **Inherit** from `Base` and whichever mixins your model needs.
3. **Define** your table-specific columns (name, email, amount, etc.).
4. **school_id** will be provided by `SchoolIsolatedMixin` — do not define it again.
5. **created_at** and **updated_at** will be provided by `TimestampMixin` — do not define them again.

When you create a new repository in `app/repositories/`:

1. **Declare** `db: AsyncSession` as a dependency (injected via `get_db`).
2. **Always** filter by `school_id` — the mixin adds the column, but the **query** must enforce the filter.
3. **Always** filter by `is_deleted == False` for soft-deletable models.
4. **Never** call `db.commit()` unless you have a specific multi-step reason. The `get_db()` generator commits automatically on success.

When you create a new route in `app/api/`:

1. **Declare** `db: AsyncSession = Depends(get_db)` in the route function signature.
2. Pass `db` to your service or repository.
3. If the route raises an exception (including HTTP exceptions), the session automatically rolls back.
4. If the route returns normally, the session automatically commits.
