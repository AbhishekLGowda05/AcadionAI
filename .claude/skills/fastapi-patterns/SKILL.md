---
name: fastapi-patterns
description: Enforces thin FastAPI transport layer for all Acadion AI endpoints
triggers:
  - "create new endpoint"
  - "refactor route"
  - "add dependency chain"
  - "FastAPI" OR "router" OR "APIRouter"
context: fork
---

# FastAPI Patterns — Acadion AI

**Core Mental Model**  
FastAPI = transport layer ONLY.  
Never contains business logic, DB queries, or complex transformations.

**Execution Pattern (MANDATORY ORDER)**  
1. Define APIRouter with module prefix  
2. Apply dependency chain (strict order):  
   `get_current_user → require_module → require_feature → require_role`  
3. Pydantic input schema validation  
4. Call service only (pass school_id from JWT context)  
5. Return exact Pydantic Response schema (never ORM objects)

**Non-Negotiable Rules**  
- Routes must be thin (≤10 lines)  
- No DB access, no business logic, no try/except (except known exception translation)  
- ALWAYS extract school_id from `ctx['user']['school_id']`  
- Use `response_model=` on every route

**Gotchas**  
- Skipping any dependency = security hole  
- Returning raw ORM = leaks internal fields  
- Trusting client school_id = multi-tenant breach

**References**  
- rules/architecture.md  
- docx: Module Architecture (vertical slice)