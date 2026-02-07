"""
Authentication Middleware

Runs on EVERY request (except health check and webhook endpoints).

Responsibilities:
- Extract Bearer token from Authorization header
- Verify JWT signature using Supabase public key (RS256)
- Decode claims: sub (user_id), school_id, role, email, exp
- Reject expired or malformed tokens with 401
- Attach verified claims to request.state for downstream use

CRITICAL: school_id is ALWAYS extracted from the verified JWT.
Never trust school_id from request body, query params, or headers.
"""
