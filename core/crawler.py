"""Recursive crawler engine used by the desktop dashboard."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from core.deduplicator import URLDeduplicator
from core.parser import extract_endpoints_from_html, extract_endpoints_from_js
from core.requester import SafeRequester


# Define callback signatures used by the GUI to receive updates.
ResultCallback = Callable[[dict[str, object]], None]
LogCallback = Callable[[str], None]
ProgressCallback = Callable[[float, str], None]
DoneCallback = Callable[[str], None]


@dataclass(slots=True)
class CrawlConfig:
    """Container for all crawler options configured from the GUI."""

    target_url: str
    headers: dict[str, str]
    max_depth: int = 2
    request_rate: float = 2.0
    respect_robots: bool = True
    allow_external: bool = False
    capture_screenshots: bool = False
    verify_ssl: bool = True
    screenshots_dir: str = "screenshots"


@dataclass(slots=True)
class CrawlResult:
    """Structured representation of a discovered endpoint record."""

    endpoint: str
    method: str
    status_code: int | None
    response_size: int | None
    type: str
    source: str


class EndpointCrawler:
    """Crawl a target site, extract endpoints, and stream results to the GUI."""

    # Store callbacks and initialize the crawl state.
    def __init__(
        self,
        config: CrawlConfig,
        on_result: ResultCallback | None = None,
        on_log: LogCallback | None = None,
        on_progress: ProgressCallback | None = None,
        on_done: DoneCallback | None = None,
    ) -> None:
        """Create a new crawler for a single scan session."""
        self.config = config
        self.on_result = on_result
        self.on_log = on_log
        self.on_progress = on_progress
        self.on_done = on_done

        # Create the reusable HTTP requester and crawl state trackers.
        self.requester = SafeRequester(
            headers=config.headers,
            timeout=12,
            rate_limit=config.request_rate,
            verify_ssl=config.verify_ssl,
        )
        self.endpoint_deduplicator = URLDeduplicator(strip_query=False)
        self.page_normalizer = URLDeduplicator(strip_query=False)
        self.visited_pages: set[str] = set()
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.robot_parser: RobotFileParser | None = None
        self.base_domain = urlparse(config.target_url).netloc.lower()
        self.browser = None
        self.screenshot_error_shown = False

    # Request a graceful stop of the active crawl.
    def stop(self) -> None:
        """Signal the crawler to stop at the next safe opportunity."""
        self.stop_event.set()

    # Toggle the paused state of the active crawl.
    def toggle_pause(self) -> bool:
        """Pause or resume the crawl and return the new paused state."""
        if self.pause_event.is_set():
            self.pause_event.clear()
            self._log("Crawler resumed.")
            return False

        self.pause_event.set()
        self._log("Crawler paused.")
        return True

    # Send a message to the GUI log if a callback is available.
    def _log(self, message: str) -> None:
        """Emit a log message to the UI callback."""
        if self.on_log:
            self.on_log(message)

    # Send a progress update to the GUI if a callback is available.
    def _progress(self, value: float, message: str) -> None:
        """Emit a progress update to the UI callback."""
        if self.on_progress:
            self.on_progress(max(0.0, min(1.0, value)), message)

    # Send a result record to the GUI table if a callback is available.
    def _push_result(self, result: CrawlResult) -> None:
        """Emit a crawl result to the UI callback."""
        if self.on_result:
            self.on_result(asdict(result))

    # Keep the worker idle while the user has paused the crawl.
    def _wait_if_paused(self) -> None:
        """Block briefly while the pause flag is active."""
        while self.pause_event.is_set() and not self.stop_event.is_set():
            time.sleep(0.2)

    # Determine whether a URL is still within the permitted scope.
    def _in_scope(self, url: str) -> bool:
        """Return True when a URL belongs to the target domain or external crawl is allowed."""
        if self.config.allow_external:
            return True
        return urlparse(url).netloc.lower() == self.base_domain

    # Load and parse robots.txt when the user enabled that option.
    def _setup_robots(self) -> None:
        """Initialize robots.txt rules for the target host when requested."""
        if not self.config.respect_robots:
            self.robot_parser = None
            return

        robots_url = urljoin(self.config.target_url, "/robots.txt")
        response, error = self.requester.fetch(robots_url, method="GET")
        if response is None:
            self._log(f"Could not load robots.txt: {error}")
            self.robot_parser = None
            return

        # Parse the robots response into a standard robot parser.
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(response.text.splitlines())
        self.robot_parser = parser
        self._log(f"Loaded robots.txt rules from {robots_url}")

    # Check whether the configured robots rules permit access to a URL.
    def _can_fetch(self, url: str) -> bool:
        """Return True when the URL is permitted by robots.txt or checks are disabled."""
        if not self.config.respect_robots or not self.robot_parser:
            return True
        user_agent = self.config.headers.get("User-Agent", "*")
        return self.robot_parser.can_fetch(user_agent, url)

    # Lazily create a headless browser when screenshot capture is enabled.
    def _get_browser(self):
        """Return a Selenium browser instance for screenshots, if available."""
        if self.browser is not None:
            return self.browser
        if self.screenshot_error_shown:
            return None

        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            from webdriver_manager.chrome import ChromeDriverManager

            # Configure a lightweight headless Chrome session for screenshots.
            options = Options()
            options.add_argument("--headless=new")
            options.add_argument("--disable-gpu")
            options.add_argument("--window-size=1440,900")
            options.add_argument("--log-level=3")
            service = Service(ChromeDriverManager().install())
            self.browser = webdriver.Chrome(service=service, options=options)
            self.browser.set_page_load_timeout(15)
            return self.browser
        except Exception as exc:
            self.screenshot_error_shown = True
            self._log(f"Screenshot capture unavailable: {exc}")
            return None

    # Save a PNG snapshot of the current page when the option is enabled.
    def _capture_screenshot(self, url: str, index: int) -> None:
        """Capture a screenshot of a page using a headless browser when available."""
        browser = self._get_browser()
        if browser is None:
            return

        try:
            output_dir = Path(self.config.screenshots_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"page_{index:04d}.png"
            browser.get(url)
            time.sleep(1)
            browser.save_screenshot(str(output_path))
            self._log(f"Saved screenshot to {output_path}")
        except Exception as exc:
            self._log(f"Screenshot failed for {url}: {exc}")

    # Crawl the target URL and recursively follow eligible internal links.
    def crawl(self) -> None:
        """Run the full crawl workflow until complete, stopped, or interrupted."""
        queue: deque[tuple[str, int, str]] = deque([(self.config.target_url, 0, self.config.target_url)])
        processed_pages = 0
        discovered_total = 1

        self._log(f"Starting crawl for {self.config.target_url}")
        self._setup_robots()

        try:
            # Process pages breadth-first so the UI updates quickly and predictably.
            while queue and not self.stop_event.is_set():
                self._wait_if_paused()
                current_url, depth, source = queue.popleft()
                normalized_page = self.page_normalizer.normalize_url(current_url)

                # Skip URLs that are out of range, duplicate, or outside the allowed scope.
                if depth > self.config.max_depth or normalized_page in self.visited_pages:
                    continue
                if not self._in_scope(current_url):
                    self._log(f"Skipping out-of-scope URL: {current_url}")
                    continue
                if not self._can_fetch(current_url):
                    self._log(f"Blocked by robots.txt: {current_url}")
                    continue

                self.visited_pages.add(normalized_page)
                self._progress(
                    processed_pages / max(discovered_total, 1),
                    f"Crawling depth {depth}: {current_url}",
                )

                # Request the current page and skip it if a network error occurs.
                response, error = self.requester.fetch(current_url, method="GET", allow_redirects=True)
                if response is None:
                    self._log(f"Request failed for {current_url}: {error}")
                    processed_pages += 1
                    continue

                content_type = response.headers.get("Content-Type", "")
                content_length = len(response.content) if response.content is not None else None
                page_type = "JS" if "javascript" in content_type or current_url.lower().endswith((".js", ".mjs")) else "HTML"

                # Record the fetched page itself in the results table once.
                if self.endpoint_deduplicator.is_new(current_url, "GET"):
                    self._push_result(
                        CrawlResult(
                            endpoint=current_url,
                            method="GET",
                            status_code=response.status_code,
                            response_size=content_length,
                            type=page_type,
                            source=source,
                        )
                    )

                # Capture screenshots only for HTML pages when enabled.
                if self.config.capture_screenshots and page_type == "HTML":
                    self._capture_screenshot(current_url, processed_pages + 1)

                # Parse the response body using the correct extractor for the content type.
                text_body = response.text if response.text else ""
                discovered_items = (
                    extract_endpoints_from_js(current_url, text_body)
                    if page_type == "JS"
                    else extract_endpoints_from_html(current_url, text_body)
                )
                self._log(f"Found {len(discovered_items)} endpoint candidates on {current_url}")

                # Probe and record each newly discovered endpoint.
                for item in discovered_items:
                    endpoint_url = item.get("url", "")
                    method = item.get("method", "GET").upper()
                    endpoint_type = item.get("type", "HTML")
                    if not endpoint_url or not self.endpoint_deduplicator.is_new(endpoint_url, method):
                        continue

                    status_code = None
                    response_size = None
                    if endpoint_type != "WebSocket" and endpoint_url.startswith(("http://", "https://")):
                        probe_info = self.requester.probe(endpoint_url)
                        status_code = probe_info.get("status_code")
                        response_size = probe_info.get("response_size")

                    self._push_result(
                        CrawlResult(
                            endpoint=endpoint_url,
                            method=method,
                            status_code=status_code,
                            response_size=response_size,
                            type=endpoint_type,
                            source=current_url,
                        )
                    )

                    # Queue follow-up HTML and JS resources for recursive crawling.
                    normalized_child = self.page_normalizer.normalize_url(endpoint_url)
                    if (
                        endpoint_type in {"HTML", "JS"}
                        and depth + 1 <= self.config.max_depth
                        and normalized_child not in self.visited_pages
                        and self._in_scope(endpoint_url)
                    ):
                        queue.append((endpoint_url, depth + 1, current_url))
                        discovered_total += 1

                processed_pages += 1

            # Report the final state when the crawl finishes or is stopped.
            state = "stopped" if self.stop_event.is_set() else "completed"
            self._progress(1.0, f"Crawl {state}.")
            self._log(f"Crawl {state} after visiting {processed_pages} pages.")
            if self.on_done:
                self.on_done(state)
        finally:
            # Clean up the browser so no headless instances are left running.
            if self.browser is not None:
                try:
                    self.browser.quit()
                except Exception:
                    pass
