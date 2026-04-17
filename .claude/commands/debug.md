# /debug — Acadion AI Debugging Workflow

## Purpose

Perform deep, structured debugging following Acadion architecture.

---

## Input

* error message OR failing behavior
* relevant module / file

---

## Execution Flow

### Step 1 — Identify Layer

Determine where the issue exists:

* model
* repository
* service
* API
* infrastructure

---

### Step 2 — Root Cause Analysis

DO NOT patch blindly.

Check:

* architecture violations
* missing school_id filters
* incorrect relationships
* dependency issues
* transaction issues

---

### Step 3 — Use Relevant Skill

* SQLAlchemy issue → use sqlalchemy-debugging
* API issue → use fastapi-patterns
* auth issue → use auth-patterns

---

### Step 4 — Validate Against Rules

* multi-tenant safety
* layer separation
* security constraints

---

### Step 5 — Fix Properly

* fix root cause
* maintain architecture
* avoid hacks

---

## Output

* root cause explanation
* corrected code
* why fix works
* edge cases handled

---

## Critical Rules

* NEVER patch without understanding root cause
* NEVER bypass architecture
* ALWAYS preserve school isolation
