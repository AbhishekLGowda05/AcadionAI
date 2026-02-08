"""
Unit Tests for Authentication Middleware.
Verifies that JWTs are correctly parsed, validated, and attached to request state.
"""
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from app.middleware.auth import AuthenticationMiddleware
from app.core.exceptions import AuthenticationError, InvalidTokenError

# --- Setup Isolated Test App ---
@pytest.fixture
def auth_client():
    """Creates a temporary FastAPI app with ONLY Auth Middleware."""
    app = FastAPI()
    app.add_middleware(AuthenticationMiddleware)

    @app.get("/protected")
    def protected_route(request: Request):
        return {
            "user_id": request.state.user_id,
            "school_id": request.state.school_id,
            "role": request.state.role
        }

    @app.get("/health")
    def health_check():
        return {"status": "ok"}

    return TestClient(app)

# --- Tests ---

def test_public_path_bypass(auth_client):
    """Scenario: Public endpoints should not require auth."""
    response = auth_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_missing_auth_header(auth_client):
    """Scenario: Protected endpoint accessed without header."""
    # We expect the middleware to raise AuthenticationError, 
    # which FastAPI converts to 401 (or 403 depending on handler, usually 401).
    # Since we don't have the exception handler installed in this bare app, 
    # it might raise the raw error. We catch it.
    with pytest.raises(AuthenticationError):
        auth_client.get("/protected")

def test_invalid_bearer_scheme(auth_client):
    """Scenario: Header exists but missing 'Bearer ' prefix."""
    with pytest.raises(AuthenticationError):
        auth_client.get("/protected", headers={"Authorization": "Basic 123"})

def test_valid_token_flow(auth_client, create_test_token):
    """Scenario: Valid token -> Success & State Attached."""
    token = create_test_token(user_id="u1", school_id="s1", role="teacher")
    
    # We must patch verifying the token since it uses a real secret 
    # but the middleware imports verify_supabase_jwt.
    # Actually, since create_test_token uses the same SECRET as config, 
    # it should work natively if env vars are set correctly!
    
    response = auth_client.get(
        "/protected",
        headers={"Authorization": f"Bearer {token}"}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == "u1"
    assert data["school_id"] == "s1"
    assert data["role"] == "teacher"

def test_token_missing_school_id(auth_client, create_test_token):
    """Scenario: Valid token signature, but missing critical claim."""
    token = create_test_token(school_id="") # Empty school_id
    
    with pytest.raises(AuthenticationError) as exc:
        auth_client.get(
            "/protected", 
            headers={"Authorization": f"Bearer {token}"}
        )
    assert "missing school association" in str(exc.value.message)