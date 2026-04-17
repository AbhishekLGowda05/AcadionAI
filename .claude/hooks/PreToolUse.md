---
name: PreToolUse
description: Permission and architecture gate before ANY tool use or code generation
---

# PreToolUse Hook — Acadion AI

**Purpose**  
Block violations BEFORE Claude generates or executes anything.

**Mandatory Gates (stop immediately if any fail)**

1. **Multi-Tenant Safety**  
   - Is school_id being sourced from JWT / get_current_user?  
   - Will every DB query include school_id filter?

2. **Layer Compliance**  
   - Task respects Middleware → Dependencies → Services → Repositories?  
   - No DB logic in routes, no business logic in repositories?

3. **Security & Auth**  
   - Full dependency chain present (get_current_user → require_module → require_role)?  
   - No direct Supabase Admin API bypass or dummy-email leakage?

4. **Finance / Critical Paths**  
   - Any monetary operation atomic and idempotent?

**Behaviour on violation**  
- STOP execution  
- Reply with exact violation + corrected approach  
- Do not proceed until user confirms fix

Goal: Prevent architectural or security errors at source.