"""
Standalone configuration — reads from .env file or environment variables.

No dependency on the backend. Loads only the 3 credentials needed.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv


def load_config(env_path: str | None = None) -> dict[str, str]:
    """
    Load required environment variables.

    Looks for .env in the school_ingestion folder by default.
    Returns a dict with SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, DATABASE_URL, ADMIN_UUID.
    """
    if env_path:
        load_dotenv(env_path)
    else:
        # Try .env in the same directory as this file
        here = os.path.dirname(os.path.abspath(__file__))
        load_dotenv(os.path.join(here, ".env"))

    required = ["SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "DATABASE_URL", "ADMIN_UUID"]
    config: dict[str, str] = {}

    for key in required:
        val = os.getenv(key)
        if not val:
            print(f"ERROR: Missing required env var: {key}", file=sys.stderr)
            print(f"  Set it in .env or export it.", file=sys.stderr)
            sys.exit(1)
        config[key] = val

    return config
