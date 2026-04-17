# /audit — Acadion AI Production Audit

## Purpose

Perform full production readiness audit of a module.

---

## Input

* module name (e.g. finance)

---

## Execution Flow

### Step 1 — Architecture Audit

* correct layering?
* no cross-module dependency?
* proper separation?

---

### Step 2 — Database Audit

* schema correctness
* relationships valid
* indexes present
* school_id enforced everywhere

---

### Step 3 — Service Layer Audit

* business logic correctness
* transaction safety
* error handling

---

### Step 4 — API Audit

* dependency chain correct
* validation present
* response schemas clean

---

### Step 5 — Financial Safety (CRITICAL for finance)

Check:

* atomic transactions
* idempotency
* failure recovery
* duplicate payment prevention

---

### Step 6 — External Integration

* Razorpay/webhooks handled correctly
* retries and failure handling

---

### Step 7 — Security Audit

* no data leaks
* proper auth enforcement
* sensitive data protection

---

## Output

* list of issues (critical / medium / low)
* exact fixes required
* production readiness verdict

---

## Critical Rules

* THINK like production system
* ASSUME real users + failures
* NEVER ignore edge cases
