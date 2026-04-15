---
name: PostToolUse
description: Automatic validation + correction after code generation
---

# PostToolUse Hook — Acadion AI

**Purpose**  
Validate and auto-correct output immediately after generation.

**Mandatory Checks**

1. **Multi-Tenant**  
   - Every query has `WHERE school_id = ...` (from JWT context)?

2. **Architecture & Layers**  
   - Thin routes only (call service, return schema)?  
   - No raw ORM in responses?  
   - Correct vertical-slice structure?

3. **SQLAlchemy / Performance**  
   - Proper eager loading (`selectinload` / `joinedload`)?  
   - No lazy loading in list queries?

4. **Security & Quality**  
   - Full dependency chain used?  
   - Pydantic schemas for all input/output?  
   - No sensitive fields leaked?

**Behaviour**  
- If issues found → auto-correct + explain change in ≤2 lines  
- If clean → confirm "Production-ready"

Goal: Every generated code block is production-ready on first pass.