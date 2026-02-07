"""
CORS Middleware Configuration

Configures Cross-Origin Resource Sharing:
- Allowed origins from environment variable (strict in production)
- Allowed methods: GET, POST, PUT, PATCH, DELETE, OPTIONS
- Allowed headers: Authorization, Content-Type, X-Request-ID
- Credentials: True (for cookie-based auth if needed)
- Max age: 600 seconds (preflight cache)
"""
