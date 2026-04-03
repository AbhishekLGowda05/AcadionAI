#!/usr/bin/env python3
"""
Security Key Generator

Generates secure keys for the .env file.

Usage:
    python scripts/generate_keys.py
"""

from cryptography.fernet import Fernet
import secrets


def generate_all_keys():
    """Generate all required security keys."""
    
    print("=" * 70)
    print("AcadionAI Backend — Security Key Generator")
    print("=" * 70)
    print()
    
    # 1. Fernet Encryption Key (for PII encryption)
    encryption_key = Fernet.generate_key().decode()
    print("1. ENCRYPTION_KEY (Fernet, for Aadhaar/PII):")
    print(f"   {encryption_key}")
    print()
    
    # 2. HMAC Signing Secret (for request signing)
    hmac_secret = secrets.token_urlsafe(32)
    print("2. HMAC_SIGNING_SECRET (for API request signing):")
    print(f"   {hmac_secret}")
    print()

if __name__ == "__main__":
    generate_all_keys()