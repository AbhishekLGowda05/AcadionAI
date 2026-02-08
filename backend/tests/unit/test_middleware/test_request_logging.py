"""
Unit Tests for Request Logging Middleware.
Verifies correlation IDs and audit context.
"""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.middleware.request_logging import RequestLoggingMiddleware

def test_correlation_id_generation():
    """Scenario: Request without ID gets one generated."""
    app = FastAPI()
    app.add_middleware(RequestLoggingMiddleware)
    
    @app.get("/")
    def index(): return {}

    client = TestClient(app)
    response = client.get("/")
    
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) > 0

def test_correlation_id_passthrough():
    """Scenario: Request WITH ID preserves it."""
    app = FastAPI()
    app.add_middleware(RequestLoggingMiddleware)
    
    @app.get("/")
    def index(): return {}

    client = TestClient(app)
    fake_id = "trace-123"
    response = client.get("/", headers={"X-Request-ID": fake_id})
    
    assert response.headers["X-Request-ID"] == fake_id