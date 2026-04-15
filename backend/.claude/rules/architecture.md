# Architecture Rules — Acadion AI

## Layer Enforcement

Strict order:
Middleware → Dependencies → Services → Repositories → Database

### Forbidden:

* Routes calling repositories directly
* Services bypassing repositories
* Business logic in routes
* Cross-module imports

---

## Repository Rules

* Every query MUST include school_id
* No commit inside repository
* Use eager loading for relationships
* Handle DB errors and translate to domain errors

---

## Service Rules

* Handle all business logic
* Control transactions
* Ensure atomic operations
* Validate inputs before DB operations

---

## Module Isolation

* Modules must not depend on each other
* Only shared layers:
  core/, db/, infrastructure/

---

## Performance Rules

* Avoid N+1 queries
* Use Redis for frequently accessed data
* DB only on cache miss

school_id must be:
- mandatory in ALL repository methods
- of type int ONLY
- NEVER optional
- NEVER inferred from request body

Violation = critical security failure