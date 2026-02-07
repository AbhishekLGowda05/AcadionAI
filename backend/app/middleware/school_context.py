"""
School Context Middleware

Runs after auth middleware on protected routes.

Responsibilities:
- Extract school_id from verified JWT claims (request.state)
- Load school config from Redis cache (or DB on cache miss)
- Attach school config to request.state.school_config
- Validate school is active (not suspended/deleted)
- Log school context for structured logging

This makes school config available to all downstream dependencies
without repeated cache/DB lookups per request.
"""
