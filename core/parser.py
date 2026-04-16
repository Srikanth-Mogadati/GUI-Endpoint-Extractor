"""Endpoint extraction helpers for HTML and JavaScript content."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import jsbeautifier


# Ignore non-network schemes that are not crawlable endpoints.
EXCLUDED_SCHEMES = ("mailto:", "tel:", "javascript:", "data:")

# Group common static asset suffixes for type classification.
STATIC_SUFFIXES = (
    ".css",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".webp",
    ".map",
)


# Label a discovered URL so the UI can filter by endpoint type.
def classify_endpoint(url: str) -> str:
    """Return a human-friendly category for a discovered endpoint."""
    lower_url = (url or "").lower()
    if lower_url.startswith(("ws://", "wss://")):
        return "WebSocket"
    if "graphql" in lower_url:
        return "GraphQL"
    if "/api/" in lower_url or re.search(r"/api/v\d+", lower_url):
        return "API"
    if lower_url.endswith((".js", ".mjs")):
        return "JS"
    if lower_url.endswith(STATIC_SUFFIXES):
        return "Static"
    return "HTML"


# Identify whether an attribute value looks like a URL or route.
def _looks_like_url(value: str) -> bool:
    """Return True when a string appears to be a network path or route."""
    lower_value = value.lower().strip()
    return lower_value.startswith(("http://", "https://", "//", "/", "./", "../", "?", "ws://", "wss://")) or any(
        token in lower_value for token in ("/api/", "graphql", "socket")
    )


# Clean and resolve a candidate value into an absolute or normalized URL.
def _clean_candidate(candidate: str, base_url: str) -> str | None:
    """Resolve a discovered candidate string against the current page URL."""
    value = (candidate or "").strip()
    if not value or value.lower().startswith(EXCLUDED_SCHEMES):
        return None
    if value.startswith("#"):
        return None
    return urljoin(base_url, value)


# Deduplicate endpoint records extracted from the same document.
def _unique_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Remove duplicate endpoint entries while preserving order."""
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, str]] = []
    for record in records:
        key = (record["url"], record["method"], record["type"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(record)
    return unique


# Extract URL-bearing attributes and inline script routes from HTML.
def extract_endpoints_from_html(base_url: str, html: str) -> list[dict[str, str]]:
    """Parse HTML and return discovered endpoints with inferred metadata."""

    # Prefer the faster lxml parser and fall back gracefully when unavailable.
    try:
        soup = BeautifulSoup(html or "", "lxml")
    except Exception:
        soup = BeautifulSoup(html or "", "html.parser")

    results: list[dict[str, str]] = []

    # Collect standard URL-bearing attributes from HTML tags.
    for tag in soup.find_all(True):
        for attr_name in ("href", "src", "action"):
            attr_value = tag.get(attr_name)
            if not isinstance(attr_value, str):
                continue

            endpoint = _clean_candidate(attr_value, base_url)
            if not endpoint:
                continue

            method = "GET"
            if tag.name == "form":
                method = str(tag.get("method", "GET")).upper()

            endpoint_type = classify_endpoint(endpoint)
            if tag.name == "script" or endpoint.lower().endswith((".js", ".mjs")):
                endpoint_type = "JS"

            results.append({"url": endpoint, "method": method, "type": endpoint_type})

        # Inspect data-* attributes for embedded routes or API paths.
        for attr_name, attr_value in tag.attrs.items():
            if not str(attr_name).startswith("data-"):
                continue

            values = attr_value if isinstance(attr_value, list) else [attr_value]
            for value in values:
                if not isinstance(value, str) or not _looks_like_url(value):
                    continue

                endpoint = _clean_candidate(value, base_url)
                if endpoint:
                    results.append({"url": endpoint, "method": "GET", "type": classify_endpoint(endpoint)})

    # Parse inline JavaScript to extract AJAX and API endpoints.
    for script in soup.find_all("script"):
        script_text = script.string or script.get_text(strip=False)
        if script_text:
            results.extend(extract_endpoints_from_js(base_url, script_text))

    return _unique_records(results)


# Extract network endpoints embedded in JavaScript code.
def extract_endpoints_from_js(base_url: str, js_content: str) -> list[dict[str, str]]:
    """Parse JavaScript and return discovered endpoints and inferred methods."""
    results: list[dict[str, str]] = []

    # Beautify the script so regex-based pattern matching is more reliable.
    try:
        formatted = jsbeautifier.beautify(js_content or "")
    except Exception:
        formatted = js_content or ""

    # Match fetch() calls and infer the request method when specified.
    for match in re.finditer(r"fetch\(\s*['\"]([^'\"]+)['\"]\s*(?:,\s*\{(.*?)\})?", formatted, re.IGNORECASE | re.DOTALL):
        endpoint = _clean_candidate(match.group(1), base_url)
        options_block = match.group(2) or ""
        method_match = re.search(r"method\s*:\s*['\"]([A-Z]+)['\"]", options_block, re.IGNORECASE)
        method = method_match.group(1).upper() if method_match else "GET"
        if endpoint:
            results.append({"url": endpoint, "method": method, "type": classify_endpoint(endpoint)})

    # Match direct axios helper calls such as axios.get() and axios.post().
    for match in re.finditer(r"axios\.(get|post|put|delete|patch|options)\s*\(\s*['\"]([^'\"]+)['\"]", formatted, re.IGNORECASE):
        endpoint = _clean_candidate(match.group(2), base_url)
        method = match.group(1).upper()
        if endpoint:
            results.append({"url": endpoint, "method": method, "type": classify_endpoint(endpoint)})

    # Match axios() configuration objects with explicit method and URL keys.
    for match in re.finditer(r"axios\s*\(\s*\{(.*?)\}\s*\)", formatted, re.IGNORECASE | re.DOTALL):
        body = match.group(1)
        url_match = re.search(r"url\s*:\s*['\"]([^'\"]+)['\"]", body, re.IGNORECASE)
        method_match = re.search(r"method\s*:\s*['\"]([A-Z]+)['\"]", body, re.IGNORECASE)
        if not url_match:
            continue
        endpoint = _clean_candidate(url_match.group(1), base_url)
        method = method_match.group(1).upper() if method_match else "GET"
        if endpoint:
            results.append({"url": endpoint, "method": method, "type": classify_endpoint(endpoint)})

    # Match legacy XMLHttpRequest open() usage with explicit HTTP methods.
    for match in re.finditer(r"\.open\(\s*['\"]([A-Z]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]", formatted, re.IGNORECASE):
        endpoint = _clean_candidate(match.group(2), base_url)
        method = match.group(1).upper()
        if endpoint:
            results.append({"url": endpoint, "method": method, "type": classify_endpoint(endpoint)})

    # Match generic string routes for REST, GraphQL, and WebSocket patterns.
    for match in re.finditer(r"['\"]([^'\"]*(?:/api(?:/v\d+)?/[^'\"]*|/graphql[^'\"]*|wss?://[^'\"]+)[^'\"]*)['\"]", formatted, re.IGNORECASE):
        endpoint = _clean_candidate(match.group(1), base_url)
        if endpoint:
            results.append({"url": endpoint, "method": "GET", "type": classify_endpoint(endpoint)})

    return _unique_records(results)
