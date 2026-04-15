# Security Rules — Acadion AI

## Multi-Tenant Security

* Every request must be scoped to school_id
* NEVER allow cross-tenant data access
* ALWAYS validate school_id at repository level

---

## Authentication

* JWT is the only trusted identity source
* NEVER trust frontend-provided identity
* ALWAYS verify token via Supabase

---

## Authorization

* Enforce:

  * module access
  * feature flags
  * role checks

---

## Data Protection

* Encrypt sensitive data (bank, Aadhaar, etc.)
* NEVER log sensitive fields
* NEVER expose internal IDs unnecessarily

---

## API Security

* Rate limiting via Redis
* Validate all inputs
* Reject malformed requests early
