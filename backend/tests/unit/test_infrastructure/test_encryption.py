import pytest
from app.infrastructure.encryption import EncryptionService
from app.core.exceptions import EncryptionError, InvalidDataError

# Fixture to get a fresh service instance
@pytest.fixture
def crypto_service():
    # Uses the valid key injected by conftest.py
    return EncryptionService()

def test_encrypt_decrypt_string(crypto_service):
    """
    Scenario: Encrypt a simple string and decrypt it back.
    Expected: Original string matches decrypted string.
    """
    original = "secret-password-123"
    encrypted = crypto_service.encrypt(original)
    
    assert encrypted != original
    assert len(encrypted) > len(original)
    
    decrypted = crypto_service.decrypt(encrypted)
    assert decrypted == original

def test_encrypt_decrypt_dict(crypto_service):
    """
    Scenario: Encrypt a dictionary (PII).
    Expected: Decrypts back to a dictionary object.
    """
    data = {"name": "Alice", "score": 100, "is_active": True}
    encrypted = crypto_service.encrypt_dict(data)
    
    decrypted = crypto_service.decrypt_dict(encrypted)
    assert decrypted == data
    assert decrypted["score"] == 100

def test_decrypt_invalid_token(crypto_service):
    """
    Scenario: Try to decrypt garbage data.
    Expected: Raises EncryptionError.
    """
    with pytest.raises(EncryptionError):
        crypto_service.decrypt("invalid-base64-garbage")

def test_aadhaar_validation(crypto_service):
    """
    Scenario: Encrypt valid and invalid Aadhaar numbers.
    """
    # Valid (12 digits)
    encrypted = crypto_service.encrypt_aadhaar("123456789012")
    assert crypto_service.decrypt_aadhaar(encrypted) == "123456789012"
    
    # Invalid (Letters)
    with pytest.raises(InvalidDataError):
        crypto_service.encrypt_aadhaar("12345678901A")
        
    # Invalid (Length)
    with pytest.raises(InvalidDataError):
        crypto_service.encrypt_aadhaar("123")