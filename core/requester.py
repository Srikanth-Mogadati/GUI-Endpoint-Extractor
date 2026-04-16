"""HTTP request helpers with retry, timeout, and rate-limiting support."""

from __future__ import annotations

import threading
import time
from typing import Any

import requests
from requests import Response
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class SafeRequester:
    """Perform resilient HTTP requests for crawling and endpoint probing."""

    # Initialize the shared HTTP session and retry strategy.
    def __init__(
        self,
        headers: dict[str, str] | None = None,
        timeout: int = 10,
        rate_limit: float = 2.0,
        verify_ssl: bool = True,
    ) -> None:
        """Create a new requester with rate limiting and retry behavior."""
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self._min_interval = 1.0 / rate_limit if rate_limit > 0 else 0.0
        self._lock = threading.Lock()
        self._last_request_at = 0.0

        # Build a default browser-like header set for consistent crawling.
        self.headers = {
            "User-Agent": "EndpointExtractor/1.0 (+https://local.desktop.app)",
            "Accept": "text/html,application/json,application/javascript,*/*;q=0.8",
        }
        if headers:
            self.headers.update({key: value for key, value in headers.items() if value})

        # Create the requests session with retry adapters attached.
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        retry_strategy = Retry(
            total=2,
            connect=2,
            read=2,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=frozenset(["HEAD", "GET", "OPTIONS"]),
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    # Pause briefly when needed to honor the configured request rate.
    def _respect_rate_limit(self) -> None:
        """Sleep as needed so the request rate stays within the configured limit."""
        if self._min_interval <= 0:
            return

        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_request_at
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last_request_at = time.monotonic()

    # Execute a single HTTP request and capture any network errors.
    def fetch(
        self,
        url: str,
        method: str = "GET",
        allow_redirects: bool = True,
        stream: bool = False,
    ) -> tuple[Response | None, str | None]:
        """Send an HTTP request and return the response or an error message."""
        self._respect_rate_limit()

        try:
            response = self.session.request(
                method=method.upper(),
                url=url,
                timeout=self.timeout,
                allow_redirects=allow_redirects,
                verify=self.verify_ssl,
                stream=stream,
            )
            return response, None
        except requests.exceptions.SSLError as exc:
            return None, f"SSL error: {exc}"
        except requests.exceptions.Timeout:
            return None, "Request timed out"
        except requests.exceptions.TooManyRedirects:
            return None, "Too many redirects"
        except requests.exceptions.RequestException as exc:
            return None, str(exc)

    # Probe an endpoint and collect its response metadata for the table view.
    def probe(self, url: str) -> dict[str, Any]:
        """Return response metadata for an endpoint using HEAD with GET fallback."""
        response, error = self.fetch(url, method="HEAD", allow_redirects=True, stream=True)

        # Fall back to a GET request when HEAD is not supported or useful.
        if response is None or response.status_code >= 400:
            response, error = self.fetch(url, method="GET", allow_redirects=True, stream=False)

        # Surface a structured failure result for the caller.
        if response is None:
            return {
                "status_code": None,
                "response_size": None,
                "content_type": "",
                "error": error,
            }

        # Determine the response size from the header or downloaded content.
        size_header = response.headers.get("Content-Length")
        response_size: int | None = None
        if size_header and size_header.isdigit():
            response_size = int(size_header)
        elif hasattr(response, "content"):
            response_size = len(response.content)

        return {
            "status_code": response.status_code,
            "response_size": response_size,
            "content_type": response.headers.get("Content-Type", ""),
            "error": None,
        }
