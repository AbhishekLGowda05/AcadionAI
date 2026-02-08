"""
Unit Tests for CORS Middleware.
Verifies cross-origin resource sharing configuration.
"""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.middleware.cors import add_cors_middleware

def test_cors_preflight():
    """Scenario: Browser sends OPTIONS request."""
    app = FastAPI()
    add_cors_middleware(app)
    
    @app.get("/")
    def home(): return {}

    client = TestClient(app)
    
    headers = {
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "Authorization"
    }
    
    response = client.options("/", headers=headers)
    
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "Authorization" in response.headers["access-control-allow-headers"]
    assert "GET" in response.headers["access-control-allow-methods"]