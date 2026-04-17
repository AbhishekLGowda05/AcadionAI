---
name: auth-patterns
description: Supabase Auth + multi-tenant identity patterns for Acadion AI
triggers:
  - "login" OR "signup" OR "OTP"
  - "JWT" OR "get_current_user"
  - "require_module" OR "require_role"
  - "dummy email" OR "acadion.internal"
context: fork
---

# Auth Patterns — Acadion AI

**Core Identity Model**  
Two layers: Supabase Auth (dummy email) + Application (school_id + username + role).  
JWT is the ONLY trusted source.

**Execution Pattern**  
1. Always use `get_current_user` dependency (never parse token manually)  
2. Enforce full chain: require_module → require_feature → require_role  
3. User creation: Supabase Admin API ONLY + dummy email `{username}.{school_id}@acadion.internal`  
4. Initial password: `{username}{DDMMYYYY}{school_id}` → force change on first login  
5. NEVER expose dummy email in any response or log

**Security Rules**  
- school_id always from JWT  
- NEVER trust frontend identity  
- NEVER bypass dependency chain  
- Rate-limit OTP and signup attempts via Redis

**Gotchas**  
- Using real email as identity = collision risk  
- Manual JWT parsing = security hole  
- Skipping role/module check = unauthorised access

**References**  
- docx: Auth Module Complete Developer Guide  
- rules/security.md