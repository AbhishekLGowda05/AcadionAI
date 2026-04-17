---
name: sqlalchemy-debugging
description: Systematic debugging of ORM relationships, queries, sessions, and N+1 issues in Acadion AI
triggers:
  - "relationship error"
  - "N+1" OR "lazy loading"
  - "back_populates"
  - "UnmappedColumnError"
  - "SQLAlchemy"
context: fork
---

# SQLAlchemy Debugging — Acadion AI

**Debugging Process (MANDATORY)**  
1. Identify layer (model / repo / service / transaction)  
2. Validate model: `__tablename__`, ForeignKey, mixins, TYPE_CHECKING guards  
3. Check relationships: back_populates on BOTH sides, correct lazy strategy  
4. Inspect query: school_id filter present? selectinload/joinedload used?  
5. Session lifecycle: commit only in service, flush in repo  
6. Performance: never rely on lazy in list queries

**Critical Rules**  
- Every relationship MUST have matching back_populates  
- List queries: ALWAYS use `selectinload` (one-to-many) or `joinedload` (many-to-one)  
- Repositories: school_id + soft-delete filter in EVERY query  
- NEVER bypass ORM with raw SQL unless last resort

**Gotchas**  
- Missing back_populates = silent sync bugs  
- Lazy loading in lists = N+1 death  
- No school_id filter = multi-tenant leak  
- Session closed too early = "object is detached" errors

**References**  
- docx: Module Architecture (Chapter 2)  
- rules/architecture.md