"""URL normalization and deduplication helpers."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


class URLDeduplicator:
    """Normalize URLs and track which endpoint and method combinations were seen."""

    # Initialize the deduplicator state for a crawl session.
    def __init__(self, strip_query: bool = False) -> None:
        """Create a new URL deduplicator."""
        self.strip_query = strip_query
        self._seen: set[tuple[str, str]] = set()

    # Canonicalize a URL to improve duplicate detection.
    def normalize_url(self, url: str) -> str:
        """Return a normalized representation of a URL."""
        raw = (url or "").strip()
        if not raw:
            return ""

        # Expand scheme-relative URLs so they normalize consistently.
        if raw.startswith("//"):
            raw = f"https:{raw}"

        # Split the URL into components for safe normalization.
        parsed = urlsplit(raw)
        scheme = parsed.scheme.lower()
        netloc = parsed.netloc.lower()
        path = parsed.path or "/"

        # Collapse repeated slashes and drop unnecessary trailing slashes.
        path = re.sub(r"/{2,}", "/", path)
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]

        # Remove default ports to avoid duplicate host representations.
        if netloc.endswith(":80") and scheme == "http":
            netloc = netloc[:-3]
        if netloc.endswith(":443") and scheme == "https":
            netloc = netloc[:-4]

        # Sort query parameters for stable comparison when they are preserved.
        query = ""
        if not self.strip_query and parsed.query:
            query = urlencode(sorted(parse_qsl(parsed.query, keep_blank_values=True)), doseq=True)

        return urlunsplit((scheme, netloc, path, query, "")) if scheme or netloc else path

    # Return whether the endpoint and method combination is new.
    def is_new(self, url: str, method: str = "GET") -> bool:
        """Return True when the endpoint and method have not been seen yet."""
        key = (self.normalize_url(url), method.upper())
        if key in self._seen:
            return False
        self._seen.add(key)
        return True

    # Clear the internal deduplication state.
    def clear(self) -> None:
        """Reset the stored URL history."""
        self._seen.clear()
