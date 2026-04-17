# /test — Acadion AI Testing Workflow

## Purpose

Validate correctness, edge cases, and production readiness.

---

## Input

* module / endpoint / feature

---

## Execution Flow

### Step 1 — Functional Validation

Check:

* correct responses
* expected behavior
* schema correctness

---

### Step 2 — Edge Case Testing

* invalid inputs
* missing fields
* boundary conditions

---

### Step 3 — Security Validation

* role enforcement
* module access
* school isolation

---

### Step 4 — Transaction Safety

* partial failures handled?
* rollback working?
* idempotency ensured?

---

### Step 5 — Performance Check

* unnecessary DB calls?
* N+1 queries?
* caching used?

---

## Output

* test scenarios
* potential issues
* fixes if needed
* production readiness status

---

## Critical Rules

* ALWAYS test multi-tenant safety
* ALWAYS test failure scenarios
* NEVER assume happy path only
