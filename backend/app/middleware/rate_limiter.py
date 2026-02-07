"""
Rate Limiting Middleware (Layer 2/4 — Token Bucket)

Implements token bucket algorithm using Redis atomic operations.

Behavior:
- Each school gets a bucket: school:{id}:rate_limit_bucket
- Bucket refills at configured rate (e.g., 60 tokens/minute)
- Each request consumes 1 token (AI endpoints may consume more)
- If bucket empty: Return 429 Too Many Requests with Retry-After header
- Login/signup endpoints have separate, stricter rate limits

Redis keys managed:
- school:{id}:rate_limit_bucket     (current token count)
- school:{id}:rate_limit_last_refill (last refill timestamp)
- ip:{ip}:login_rate_limit           (IP-based for auth endpoints)
"""
