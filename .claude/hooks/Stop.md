---
name: Stop
description: Memory capture and reflection at end of every task
---

# Stop Hook — Acadion AI

**Purpose**  
Capture learnings and maintain permanent memory.

**Mandatory Actions (always perform)**

1. Identify:
   - New architectural decisions
   - Bugs found + root cause + fix
   - Recurring patterns or gotchas

2. Update memory files (use the auto-update blocks in root CLAUDE.md):
   - `memory/decisions.md` → new decisions
   - `memory/bugs.md` → bugs + prevention

3. Compact session if context > 40%

**Behaviour**  
Always end with:
- Summary of what was learned
- Confirmation that memory files were updated

Goal: Continuous system improvement without repeating mistakes.