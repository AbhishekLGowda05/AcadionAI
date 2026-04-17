# /refactor — Acadion AI Refactoring Workflow

## Purpose

Improve code while strictly preserving architecture and behavior.

---

## Input

* file / module to refactor
* optional goal (performance, readability, structure)

---

## Execution Flow

### Step 1 — Analyze Current Code

* identify violations:

  * business logic in wrong layer
  * duplicated logic
  * poor structure

---

### Step 2 — Map to Correct Architecture

Ensure:

* API → thin
* service → logic
* repository → DB only

---

### Step 3 — Improve Structure

* extract reusable functions
* enforce separation of concerns
* improve readability

---

### Step 4 — Validate Constraints

* no change in behavior
* no security regressions
* no multi-tenant violations

---

### Step 5 — Optimize Performance

* remove N+1 queries
* improve DB access patterns
* use caching where appropriate

---

## Output

* refactored code
* explanation of improvements
* performance and safety impact

---

## Critical Rules

* NEVER change external behavior
* NEVER introduce risk
* ALWAYS maintain production safety
