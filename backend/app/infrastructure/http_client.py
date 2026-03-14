"""
Async HTTP Client — External API Communication with Retry Logic

Shared ``httpx.AsyncClient`` with:
    - Connection pooling (configurable pool size)
    - Configurable timeouts
    - Exponential backoff retry for transient failures
    - Smart retry logic (retry 5xx/network errors, skip 4xx)
    - Rate-limit handling (respects ``Retry-After`` header)
    - Request / response logging (sanitised — no secrets)

Future use cases:
    - Razorpay API (payments, refunds, webhooks)
    - SMS gateway (Twilio / MSG91)
    - Email service (SendGrid / Resend)
    - WhatsApp Business API
    - Google Gemini AI (via google-generativeai, but HTTP fallback available)

Lifecycle:
    - Created at application startup (``events.py``).
    - Closed at application shutdown.
    - Singleton pattern — one client shared across all requests.

Usage::

    from app.infrastructure.http_client import HttpClient

    client = HttpClient()
    await client.connect()

    response = await client.post(
        "https://api.razorpay.com/v1/orders",
        data={"amount": 50000, "currency": "INR"},
        headers={"Authorization": "Basic ..."},
    )

    await client.disconnect()
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.core.logging import get_logger

logger = get_logger(__name__)


class HttpClient:
    """
    Async HTTP client with connection pooling, retry, and observability.

    Wraps ``httpx.AsyncClient`` with sensible defaults for a multi-tenant
    SaaS backend calling external APIs.
    """

    def __init__(
        self,
        timeout: int | None = None,
        max_connections: int | None = None,
        max_retries: int | None = None,
    ) -> None:
        """
        Configure the HTTP client.

        Args:
            timeout: Request timeout in seconds.
            max_connections: Maximum concurrent connections.
            max_retries: Max retry attempts for transient failures.
        """
        self._timeout = timeout or settings.HTTP_TIMEOUT_SECONDS
        self._max_connections = max_connections or settings.HTTP_MAX_CONNECTIONS
        self._pool_size = settings.HTTP_CONNECTION_POOL_SIZE
        self._max_retries = max_retries or settings.HTTP_MAX_RETRIES
        self._client: httpx.AsyncClient | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """
        Create the underlying ``httpx.AsyncClient`` with connection pool.

        Call once during application startup.
        """
        if self._client is not None:
            logger.debug("HTTP client already connected — skipping")
            return

        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout=float(self._timeout),
                connect=10.0,
            ),
            limits=httpx.Limits(
                max_connections=self._max_connections,
                max_keepalive_connections=self._pool_size,
            ),
            follow_redirects=True,
            http2=False,  # Stick with HTTP/1.1 for broadest compatibility
        )
        logger.info(
            "HTTP client initialised (timeout=%ds, max_conn=%d, pool=%d)",
            self._timeout,
            self._max_connections,
            self._pool_size,
        )

    async def disconnect(self) -> None:
        """
        Close the HTTP client and release all connections.

        Call during application shutdown.
        """
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.info("HTTP client closed")
        else:
            logger.debug("HTTP client disconnect called but not connected")

    def _ensure_connected(self) -> httpx.AsyncClient:
        """Return the underlying client, raising if not yet connected."""
        if self._client is None:
            raise RuntimeError(
                "HTTP client not initialised. "
                "Call await http_client.connect() during startup."
            )
        return self._client

    # ------------------------------------------------------------------
    # Core request methods
    # ------------------------------------------------------------------

    async def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Send a GET request and parse the JSON response.

        Args:
            url: Target URL.
            headers: Optional HTTP headers.
            params: Optional query parameters.
            **kwargs: Additional arguments passed to ``httpx.AsyncClient.get``.

        Returns:
            Parsed JSON response as dict.

        Raises:
            ExternalServiceError: On non-2xx status or network failure.
        """
        client = self._ensure_connected()
        try:
            response = await client.get(
                url, headers=headers, params=params, **kwargs
            )
            response.raise_for_status()
            result: dict[str, Any] = response.json()
            logger.debug("GET %s → %d (%d bytes)", url, response.status_code, len(response.content))
            return result
        except httpx.HTTPStatusError as exc:
            logger.error(
                "GET %s failed: status=%d",
                url,
                exc.response.status_code,
            )
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={
                    "method": "GET",
                    "url": url,
                    "status_code": exc.response.status_code,
                },
            ) from exc
        except httpx.RequestError as exc:
            logger.error("GET %s network error: %s", url, exc)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "GET", "url": url, "error": str(exc)},
            ) from exc

    async def post(
        self,
        url: str,
        *,
        data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Send a POST request with JSON body and parse the response.

        Args:
            url: Target URL.
            data: JSON-serialisable request body.
            headers: Optional HTTP headers.
            **kwargs: Additional arguments passed to ``httpx.AsyncClient.post``.

        Returns:
            Parsed JSON response as dict.

        Raises:
            ExternalServiceError: On non-2xx status or network failure.
        """
        client = self._ensure_connected()
        try:
            response = await client.post(
                url, json=data, headers=headers, **kwargs
            )
            response.raise_for_status()
            result: dict[str, Any] = response.json()
            logger.debug("POST %s → %d (%d bytes)", url, response.status_code, len(response.content))
            return result
        except httpx.HTTPStatusError as exc:
            logger.error(
                "POST %s failed: status=%d",
                url,
                exc.response.status_code,
            )
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={
                    "method": "POST",
                    "url": url,
                    "status_code": exc.response.status_code,
                },
            ) from exc
        except httpx.RequestError as exc:
            logger.error("POST %s network error: %s", url, exc)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "POST", "url": url, "error": str(exc)},
            ) from exc

    async def post_with_retry(
        self,
        url: str,
        *,
        data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        max_retries: int | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        POST with exponential backoff retry for transient failures.

        Retry logic:
            - **5xx errors**: Retry up to ``max_retries`` times.
            - **429 Too Many Requests**: Wait for ``Retry-After`` header, then retry.
            - **Network errors**: Retry up to ``max_retries`` times.
            - **4xx errors (except 429)**: Fail immediately (client error, not transient).

        Backoff schedule: 1s → 2s → 4s → 8s (exponential with base 2).

        Args:
            url: Target URL.
            data: JSON-serialisable request body.
            headers: Optional HTTP headers.
            max_retries: Override default max retries.
            **kwargs: Additional arguments passed to ``httpx.AsyncClient.post``.

        Returns:
            Parsed JSON response as dict.

        Raises:
            ExternalServiceError: After all retries exhausted or on non-retryable error.
        """
        retries = max_retries if max_retries is not None else self._max_retries
        client = self._ensure_connected()
        last_exception: Exception | None = None

        for attempt in range(retries + 1):
            try:
                response = await client.post(
                    url, json=data, headers=headers, **kwargs
                )

                # 429 — Rate limited: respect Retry-After header
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", "5"))
                    if attempt < retries:
                        logger.warning(
                            "Rate limited by %s — waiting %ds (attempt %d/%d)",
                            url,
                            retry_after,
                            attempt + 1,
                            retries,
                        )
                        await asyncio.sleep(retry_after)
                        continue
                    # Final attempt — raise
                    raise ExternalServiceError(
                        service_name=self._service_name_from_url(url),
                        details={
                            "method": "POST",
                            "url": url,
                            "status_code": 429,
                            "retry_after": retry_after,
                        },
                    )

                # 4xx (non-429) — Client error, don't retry
                if 400 <= response.status_code < 500:
                    logger.error(
                        "POST %s client error: status=%d (not retryable)",
                        url,
                        response.status_code,
                    )
                    raise ExternalServiceError(
                        service_name=self._service_name_from_url(url),
                        details={
                            "method": "POST",
                            "url": url,
                            "status_code": response.status_code,
                        },
                    )

                # 5xx — Server error, retry
                if response.status_code >= 500:
                    if attempt < retries:
                        backoff = 2 ** attempt
                        logger.warning(
                            "POST %s server error %d — retrying in %ds (attempt %d/%d)",
                            url,
                            response.status_code,
                            backoff,
                            attempt + 1,
                            retries,
                        )
                        await asyncio.sleep(backoff)
                        continue
                    raise ExternalServiceError(
                        service_name=self._service_name_from_url(url),
                        details={
                            "method": "POST",
                            "url": url,
                            "status_code": response.status_code,
                            "attempts": attempt + 1,
                        },
                    )

                # Success (2xx / 3xx)
                response.raise_for_status()
                result: dict[str, Any] = response.json()
                if attempt > 0:
                    logger.info(
                        "POST %s succeeded after %d retries",
                        url,
                        attempt,
                    )
                return result

            except ExternalServiceError:
                raise
            except httpx.RequestError as exc:
                last_exception = exc
                if attempt < retries:
                    backoff = 2 ** attempt
                    logger.warning(
                        "POST %s network error — retrying in %ds (attempt %d/%d): %s",
                        url,
                        backoff,
                        attempt + 1,
                        retries,
                        exc,
                    )
                    await asyncio.sleep(backoff)
                    continue

        # All retries exhausted
        logger.error(
            "POST %s failed after %d attempts: %s",
            url,
            retries + 1,
            last_exception,
        )
        raise ExternalServiceError(
            service_name=self._service_name_from_url(url),
            details={
                "method": "POST",
                "url": url,
                "attempts": retries + 1,
                "last_error": str(last_exception),
            },
        )

    async def download_file(self, url: str, *, headers: dict[str, str] | None = None) -> bytes:
        """
        Download a file as raw bytes using streaming.

        Suitable for downloading invoices, reports, or other binary files
        from external services.

        Args:
            url: File URL.
            headers: Optional HTTP headers (e.g. authorization).

        Returns:
            Raw file bytes.

        Raises:
            ExternalServiceError: On non-2xx status or network failure.
        """
        client = self._ensure_connected()
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            logger.debug(
                "Downloaded file from %s (%d bytes)",
                url,
                len(response.content),
            )
            return response.content
        except httpx.HTTPStatusError as exc:
            logger.error("File download %s failed: status=%d", url, exc.response.status_code)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={
                    "method": "GET",
                    "url": url,
                    "status_code": exc.response.status_code,
                    "operation": "download_file",
                },
            ) from exc
        except httpx.RequestError as exc:
            logger.error("File download %s network error: %s", url, exc)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "GET", "url": url, "error": str(exc)},
            ) from exc

    async def put(
        self,
        url: str,
        *,
        data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Send a PUT request with JSON body and parse the response.

        Args:
            url: Target URL.
            data: JSON-serialisable request body.
            headers: Optional HTTP headers.
            **kwargs: Additional arguments.

        Returns:
            Parsed JSON response as dict.

        Raises:
            ExternalServiceError: On non-2xx status or network failure.
        """
        client = self._ensure_connected()
        try:
            response = await client.put(url, json=data, headers=headers, **kwargs)
            response.raise_for_status()
            result: dict[str, Any] = response.json()
            logger.debug("PUT %s → %d", url, response.status_code)
            return result
        except httpx.HTTPStatusError as exc:
            logger.error("PUT %s failed: status=%d", url, exc.response.status_code)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "PUT", "url": url, "status_code": exc.response.status_code},
            ) from exc
        except httpx.RequestError as exc:
            logger.error("PUT %s network error: %s", url, exc)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "PUT", "url": url, "error": str(exc)},
            ) from exc

    async def delete(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | None:
        """
        Send a DELETE request.

        Args:
            url: Target URL.
            headers: Optional HTTP headers.
            **kwargs: Additional arguments.

        Returns:
            Parsed JSON response, or ``None`` if response body is empty.

        Raises:
            ExternalServiceError: On non-2xx status or network failure.
        """
        client = self._ensure_connected()
        try:
            response = await client.delete(url, headers=headers, **kwargs)
            response.raise_for_status()
            logger.debug("DELETE %s → %d", url, response.status_code)
            if response.content:
                return response.json()
            return None
        except httpx.HTTPStatusError as exc:
            logger.error("DELETE %s failed: status=%d", url, exc.response.status_code)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "DELETE", "url": url, "status_code": exc.response.status_code},
            ) from exc
        except httpx.RequestError as exc:
            logger.error("DELETE %s network error: %s", url, exc)
            raise ExternalServiceError(
                service_name=self._service_name_from_url(url),
                details={"method": "DELETE", "url": url, "error": str(exc)},
            ) from exc

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _service_name_from_url(url: str) -> str:
        """
        Extract a human-readable service name from a URL for error messages.

        Examples:
            ``https://api.razorpay.com/v1/orders`` → ``razorpay.com``
            ``https://api.sendgrid.com/v3/mail/send`` → ``sendgrid.com``
        """
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            host = parsed.hostname or "unknown"
            # Strip leading 'api.' for cleaner display
            if host.startswith("api."):
                host = host[4:]
            return host
        except Exception:
            return "external-service"


# Module-level singleton — initialised by events.py lifespan via connect()
_http_client_instance: HttpClient = HttpClient()


def get_http_client() -> httpx.AsyncClient:
    """Return the raw httpx.AsyncClient. Raises RuntimeError if not yet connected."""
    client = _http_client_instance._ensure_connected()
    return client
