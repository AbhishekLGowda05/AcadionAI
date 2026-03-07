"""
Supabase Admin Auth API wrapper.

Creates users via POST /auth/v1/admin/users.
NEVER inserts directly into auth.users.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class SupabaseAdminAuth:
    """Wrapper around Supabase GoTrue Admin API."""

    def __init__(self, supabase_url: str, service_role_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.admin_url = f"{self.base_url}/auth/v1/admin/users"
        self.headers = {
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Content-Type": "application/json",
        }
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def create_user(
        self,
        email: str,
        password: str,
        school_id: int,
        role: str,
        first_name: str,
        last_name: str,
        username: str,
        dob: date | None = None,
    ) -> dict[str, Any]:
        """
        Create a Supabase Auth user via Admin API.

        Returns the full user object including 'id' (UUID).
        """
        payload: dict[str, Any] = {
            "email": email,
            "password": password,
            "email_confirm": True,
            "app_metadata": {
                "school_id": school_id,
                "role": role,
            },
            "user_metadata": {
                "first_name": first_name,
                "last_name": last_name,
                "username": username,
                "date_of_birth": dob.isoformat() if dob else None,
            },
        }

        client = await self._get_client()
        resp = await client.post(self.admin_url, headers=self.headers, json=payload)

        if resp.status_code == 422:
            logger.info("Auth user already exists for email=%s, fetching...", email)
            return await self._fetch_user_by_email(email)

        resp.raise_for_status()
        return resp.json()

    async def _fetch_user_by_email(self, email: str) -> dict[str, Any]:
        """Fetch an existing auth user by email via the Admin API."""
        client = await self._get_client()
        url = f"{self.admin_url}?filter=email%3Deq.{email}"
        resp = await client.get(url, headers=self.headers)
        resp.raise_for_status()
        data = resp.json()

        users = data.get("users", [])
        if users:
            return users[0]

        raise ValueError(f"Could not find auth user with email={email}")
