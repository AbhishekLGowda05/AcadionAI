"""
Request Logging Middleware

Logs every request with:
- Correlation ID (generated or extracted from X-Request-ID header)
- Method, path, status code, response time
- School ID and user ID (from auth context)
- Client IP and User-Agent
- Request body size (not content, for security)

Format: JSON structured logging for Render log aggregation.
"""
