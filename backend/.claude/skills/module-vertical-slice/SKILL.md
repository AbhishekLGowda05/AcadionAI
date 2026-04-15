---
name: module-vertical-slice
description: Enforces exact vertical-slice architecture for every Acadion module (models → schemas → repos → services → api)
triggers:
  - "new module"
  - "vertical slice"
  - "add feature to academic" OR "finance" OR "hr"
  - "modules/"
context: fork
---

# Module Vertical Slice — Acadion AI

**Core Mental Model**  
Each module is a self-contained vertical slice.  
Modules NEVER depend on each other — only on core/, db/, infrastructure/.

**Exact Folder Structure**  
modules/<module_name>/
├── models/
├── schemas/          # Base + Create + Update + Response
├── repositories/     # All SQL lives here
├── services/         # Business logic + transactions
└── api/              # Thin routers only


**Layer Rules (MANDATORY)**  
- Models: SchoolIsolatedMixin + relationships with back_populates  
- Schemas: 4 types + `from_attributes=True` on Response  
- Repositories: school_id filter + soft-delete + eager loading  
- Services: commit(), business rules, audit logs  
- API: thin, dependency chain, response_model=, call service only

**Gotchas**  
- Cross-module import = architecture violation  
- Business logic in repo or route = untestable debt  
- Missing school_id filter = data leak

**References**  
- docx: Module Architecture & Full-Stack Data Flow Guide (Chapters 1-10)  
- rules/architecture.md