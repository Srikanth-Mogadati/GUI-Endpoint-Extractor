"""Main dashboard window for the Endpoint Extractor desktop application."""

from __future__ import annotations

import queue
import re
import threading
from datetime import datetime
from tkinter import filedialog, messagebox
from urllib.parse import urlparse

import customtkinter as ctk

from core.crawler import CrawlConfig, EndpointCrawler
from gui.components import EndpointTable, LogPanel
from gui.themes import apply_theme
from utils.exporter import export_to_csv, export_to_json, export_to_txt
from utils.logger import configure_logging


class EndpointExtractorApp(ctk.CTk):
    """Dashboard-style GUI for crawling websites and extracting endpoints."""

    # Initialize the window, theme, and shared application state.
    def __init__(self) -> None:
        """Create the main application window and all dashboard widgets."""
        super().__init__()
        self.title("Endpoint Extractor Dashboard")
        self.geometry("1400x860")
        self.minsize(1180, 760)

        # Set up shared logging, queueing, and crawl state.
        self.logger = configure_logging()
        self.event_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.records: list[dict[str, object]] = []
        self.crawler: EndpointCrawler | None = None
        self.worker_thread: threading.Thread | None = None
        self.current_theme = "Dark"

        # Apply the initial theme and build the dashboard layout.
        self.palette = apply_theme(self, self.current_theme)
        self._build_layout()
        self._set_running_state(False)

        # Poll the worker queue continuously so the UI stays responsive.
        self.after(150, self._process_queue)

    # Build the high-level dashboard layout with sidebar and content areas.
    def _build_layout(self) -> None:
        """Create and place all major UI sections for the dashboard."""
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # Create the header strip with the app title and theme toggle.
        header = ctk.CTkFrame(self, corner_radius=12)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=14, pady=(14, 8))
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            header,
            text="Endpoint Extractor Dashboard",
            font=ctk.CTkFont(size=24, weight="bold"),
        )
        title.grid(row=0, column=0, sticky="w", padx=16, pady=14)

        self.theme_selector = ctk.CTkSegmentedButton(
            header,
            values=["Dark", "Light"],
            command=self.set_theme,
        )
        self.theme_selector.grid(row=0, column=1, sticky="e", padx=16, pady=14)
        self.theme_selector.set(self.current_theme)

        # Create the left sidebar for crawl settings, actions, and filters.
        self.sidebar = ctk.CTkScrollableFrame(self, width=320, corner_radius=12)
        self.sidebar.grid(row=1, column=0, sticky="nsw", padx=(14, 8), pady=(0, 14))
        self.sidebar.grid_columnconfigure(0, weight=1)

        # Create the main content area for progress, results, and logs.
        self.content = ctk.CTkFrame(self, corner_radius=12)
        self.content.grid(row=1, column=1, sticky="nsew", padx=(8, 14), pady=(0, 14))
        self.content.grid_rowconfigure(2, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self._build_sidebar()
        self._build_content()

    # Build the left-hand controls for crawl configuration and filtering.
    def _build_sidebar(self) -> None:
        """Create the sidebar widgets for settings, export, and filters."""
        row = 0

        # Add target configuration inputs at the top of the sidebar.
        settings_label = ctk.CTkLabel(self.sidebar, text="Target Settings", font=ctk.CTkFont(size=18, weight="bold"))
        settings_label.grid(row=row, column=0, sticky="w", padx=10, pady=(10, 6))
        row += 1

        self.url_entry = ctk.CTkEntry(self.sidebar, placeholder_text="https://example.com")
        self.url_entry.grid(row=row, column=0, sticky="ew", padx=10, pady=4)
        row += 1

        self.user_agent_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Optional User-Agent header")
        self.user_agent_entry.grid(row=row, column=0, sticky="ew", padx=10, pady=4)
        row += 1

        self.auth_token_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Optional Authorization token")
        self.auth_token_entry.grid(row=row, column=0, sticky="ew", padx=10, pady=4)
        row += 1

        # Add crawl tuning controls for depth and request speed.
        tuning_frame = ctk.CTkFrame(self.sidebar)
        tuning_frame.grid(row=row, column=0, sticky="ew", padx=10, pady=(8, 4))
        tuning_frame.grid_columnconfigure((0, 1), weight=1)

        depth_label = ctk.CTkLabel(tuning_frame, text="Depth")
        depth_label.grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        rate_label = ctk.CTkLabel(tuning_frame, text="Req/sec")
        rate_label.grid(row=0, column=1, sticky="w", padx=10, pady=(10, 2))

        self.depth_combo = ctk.CTkComboBox(tuning_frame, values=[str(i) for i in range(1, 11)], state="readonly")
        self.depth_combo.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 10))
        self.depth_combo.set("2")

        self.rate_limit_entry = ctk.CTkEntry(tuning_frame)
        self.rate_limit_entry.grid(row=1, column=1, sticky="ew", padx=10, pady=(0, 10))
        self.rate_limit_entry.insert(0, "2.0")
        row += 1

        # Add checkbox toggles for safety and optional features.
        self.respect_robots_var = ctk.BooleanVar(value=True)
        self.allow_external_var = ctk.BooleanVar(value=False)
        self.capture_screens_var = ctk.BooleanVar(value=False)
        self.verify_ssl_var = ctk.BooleanVar(value=True)

        self.respect_robots_checkbox = ctk.CTkCheckBox(self.sidebar, text="Respect robots.txt", variable=self.respect_robots_var)
        self.respect_robots_checkbox.grid(row=row, column=0, sticky="w", padx=10, pady=2)
        row += 1

        self.allow_external_checkbox = ctk.CTkCheckBox(self.sidebar, text="Allow external domains", variable=self.allow_external_var)
        self.allow_external_checkbox.grid(row=row, column=0, sticky="w", padx=10, pady=2)
        row += 1

        self.capture_screens_checkbox = ctk.CTkCheckBox(self.sidebar, text="Capture screenshots", variable=self.capture_screens_var)
        self.capture_screens_checkbox.grid(row=row, column=0, sticky="w", padx=10, pady=2)
        row += 1

        self.verify_ssl_checkbox = ctk.CTkCheckBox(self.sidebar, text="Verify SSL certificates", variable=self.verify_ssl_var)
        self.verify_ssl_checkbox.grid(row=row, column=0, sticky="w", padx=10, pady=(2, 10))
        row += 1

        # Add primary crawl action buttons for the worker thread.
        action_frame = ctk.CTkFrame(self.sidebar)
        action_frame.grid(row=row, column=0, sticky="ew", padx=10, pady=(6, 8))
        action_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.start_button = ctk.CTkButton(action_frame, text="Start", command=self.start_scan)
        self.start_button.grid(row=0, column=0, sticky="ew", padx=(10, 5), pady=10)

        self.pause_button = ctk.CTkButton(action_frame, text="Pause", command=self.pause_scan)
        self.pause_button.grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        self.stop_button = ctk.CTkButton(action_frame, text="Stop", command=self.stop_scan, fg_color="#b91c1c", hover_color="#991b1b")
        self.stop_button.grid(row=0, column=2, sticky="ew", padx=(5, 10), pady=10)
        row += 1

        # Add one-click export actions for the currently visible results.
        export_label = ctk.CTkLabel(self.sidebar, text="Export Results", font=ctk.CTkFont(size=18, weight="bold"))
        export_label.grid(row=row, column=0, sticky="w", padx=10, pady=(8, 6))
        row += 1

        export_frame = ctk.CTkFrame(self.sidebar)
        export_frame.grid(row=row, column=0, sticky="ew", padx=10, pady=(0, 10))
        export_frame.grid_columnconfigure((0, 1, 2), weight=1)

        csv_button = ctk.CTkButton(export_frame, text="CSV", command=lambda: self.export_results("csv"))
        csv_button.grid(row=0, column=0, sticky="ew", padx=(10, 5), pady=10)

        json_button = ctk.CTkButton(export_frame, text="JSON", command=lambda: self.export_results("json"))
        json_button.grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        txt_button = ctk.CTkButton(export_frame, text="TXT", command=lambda: self.export_results("txt"))
        txt_button.grid(row=0, column=2, sticky="ew", padx=(5, 10), pady=10)
        row += 1

        # Add sidebar filters for quick result refinement.
        filter_label = ctk.CTkLabel(self.sidebar, text="Filters", font=ctk.CTkFont(size=18, weight="bold"))
        filter_label.grid(row=row, column=0, sticky="w", padx=10, pady=(8, 6))
        row += 1

        self.type_filter = ctk.CTkComboBox(self.sidebar, values=["All"], command=lambda _: self.apply_filters(), state="readonly")
        self.type_filter.grid(row=row, column=0, sticky="ew", padx=10, pady=4)
        self.type_filter.set("All")
        row += 1

        self.method_filter = ctk.CTkComboBox(
            self.sidebar,
            values=["All", "GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            command=lambda _: self.apply_filters(),
            state="readonly",
        )
        self.method_filter.grid(row=row, column=0, sticky="ew", padx=10, pady=4)
        self.method_filter.set("All")
        row += 1

        self.status_filter = ctk.CTkComboBox(self.sidebar, values=["All", "Unknown"], command=lambda _: self.apply_filters(), state="readonly")
        self.status_filter.grid(row=row, column=0, sticky="ew", padx=10, pady=4)
        self.status_filter.set("All")
        row += 1

        reset_button = ctk.CTkButton(self.sidebar, text="Reset Filters", command=self.reset_filters)
        reset_button.grid(row=row, column=0, sticky="ew", padx=10, pady=(6, 12))

    # Build the results, progress, and logging panels on the main area.
    def _build_content(self) -> None:
        """Create the dashboard widgets shown in the main content area."""
        # Create the progress frame shown above the results table.
        progress_frame = ctk.CTkFrame(self.content)
        progress_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))
        progress_frame.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(progress_frame, text="Ready to scan.", anchor="w")
        self.status_label.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))

        self.progress_bar = ctk.CTkProgressBar(progress_frame)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.progress_bar.set(0)

        self.stats_label = ctk.CTkLabel(progress_frame, text="Endpoints: 0 | Visible: 0", anchor="w")
        self.stats_label.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 10))

        # Create the live endpoint table occupying the main vertical space.
        self.table = EndpointTable(self.content)
        self.table.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 8))

        # Create the crawl log panel at the bottom of the dashboard.
        self.log_panel = LogPanel(self.content)
        self.log_panel.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 12))

    # Validate and normalize the URL supplied by the user.
    def _normalize_target_url(self, raw_url: str) -> str:
        """Return a normalized HTTP or HTTPS URL from user input."""
        target = raw_url.strip()
        if not target:
            raise ValueError("Please enter a target URL.")

        if not re.match(r"^https?://", target, re.IGNORECASE):
            target = f"https://{target}"

        parsed = urlparse(target)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Please enter a valid HTTP or HTTPS URL.")
        return target

    # Build the outgoing request headers based on user inputs.
    def _collect_headers(self) -> dict[str, str]:
        """Return the optional request headers configured in the sidebar."""
        headers: dict[str, str] = {}
        user_agent = self.user_agent_entry.get().strip()
        token = self.auth_token_entry.get().strip()

        if user_agent:
            headers["User-Agent"] = user_agent
        if token:
            headers["Authorization"] = token if token.lower().startswith("bearer ") else f"Bearer {token}"
        return headers

    # Set the button states based on whether a crawl is active.
    def _set_running_state(self, running: bool) -> None:
        """Enable or disable action buttons for the current crawl state."""
        self.start_button.configure(state="disabled" if running else "normal")
        self.pause_button.configure(state="normal" if running else "disabled")
        self.stop_button.configure(state="normal" if running else "disabled")

    # Start a fresh crawl in a background thread.
    def start_scan(self) -> None:
        """Validate inputs and launch the crawler without blocking the GUI."""
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showwarning("Scan already running", "Please stop the current crawl before starting a new one.")
            return

        try:
            target_url = self._normalize_target_url(self.url_entry.get())
            max_depth = int(self.depth_combo.get())
            request_rate = float(self.rate_limit_entry.get().strip())
            if request_rate <= 0:
                raise ValueError("Requests per second must be greater than zero.")
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
            return

        # Reset the UI and in-memory state for the new scan.
        self.records.clear()
        self.table.clear()
        self.log_panel.clear()
        self.progress_bar.set(0)
        self.status_label.configure(text="Starting crawl...")
        self.stats_label.configure(text="Endpoints: 0 | Visible: 0")
        self.reset_filters()

        config = CrawlConfig(
            target_url=target_url,
            headers=self._collect_headers(),
            max_depth=max_depth,
            request_rate=request_rate,
            respect_robots=self.respect_robots_var.get(),
            allow_external=self.allow_external_var.get(),
            capture_screenshots=self.capture_screens_var.get(),
            verify_ssl=self.verify_ssl_var.get(),
        )

        # Create the crawler and wire its callbacks into the UI message queue.
        self.crawler = EndpointCrawler(
            config=config,
            on_result=self._queue_result,
            on_log=self._queue_log,
            on_progress=self._queue_progress,
            on_done=self._queue_done,
        )
        self.worker_thread = threading.Thread(target=self.crawler.crawl, daemon=True)
        self.worker_thread.start()
        self._set_running_state(True)

    # Pause or resume the currently running crawl.
    def pause_scan(self) -> None:
        """Toggle the crawl pause state while keeping the UI responsive."""
        if not self.crawler:
            return
        paused = self.crawler.toggle_pause()
        self.pause_button.configure(text="Resume" if paused else "Pause")

    # Request that the running crawl stop gracefully.
    def stop_scan(self) -> None:
        """Stop the active crawl after the current network step completes."""
        if self.crawler:
            self.crawler.stop()
            self.status_label.configure(text="Stopping crawl...")

    # Queue a result update from the background crawler thread.
    def _queue_result(self, record: dict[str, object]) -> None:
        """Pass a discovered endpoint back to the main thread."""
        self.event_queue.put(("result", record))

    # Queue a log update from the background crawler thread.
    def _queue_log(self, message: str) -> None:
        """Pass a crawler log line back to the main thread."""
        self.event_queue.put(("log", message))

    # Queue a progress update from the background crawler thread.
    def _queue_progress(self, value: float, message: str) -> None:
        """Pass a progress update back to the main thread."""
        self.event_queue.put(("progress", (value, message)))

    # Queue the final crawler state from the background thread.
    def _queue_done(self, state: str) -> None:
        """Pass the crawl completion state back to the main thread."""
        self.event_queue.put(("done", state))

    # Periodically drain the message queue and update the UI.
    def _process_queue(self) -> None:
        """Handle queued worker events on the Tk main thread."""
        try:
            while True:
                event_type, payload = self.event_queue.get_nowait()

                # Render newly discovered results and refresh the filters.
                if event_type == "result":
                    self.records.append(payload)
                    self._refresh_filter_values()
                    self.apply_filters()

                # Append crawler log lines with a local timestamp.
                elif event_type == "log":
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    message = f"[{timestamp}] {payload}"
                    self.logger.info(str(payload))
                    self.log_panel.append(message)

                # Update the progress bar and active status message.
                elif event_type == "progress":
                    value, message = payload
                    self.progress_bar.set(float(value))
                    self.status_label.configure(text=str(message))

                # Restore the action buttons when the crawl finishes.
                elif event_type == "done":
                    self._set_running_state(False)
                    self.pause_button.configure(text="Pause")
                    self.status_label.configure(text=f"Crawl {payload}.")
        except queue.Empty:
            pass
        finally:
            self.after(150, self._process_queue)

    # Refresh the filter dropdowns based on the accumulated results.
    def _refresh_filter_values(self) -> None:
        """Update filter options so new result categories become selectable."""
        types = ["All"] + sorted({str(record.get("type", "")) for record in self.records if record.get("type")})
        methods = ["All"] + sorted({str(record.get("method", "")) for record in self.records if record.get("method")})
        statuses = ["All", "Unknown"] + sorted({str(record.get("status_code")) for record in self.records if record.get("status_code") is not None})

        current_type = self.type_filter.get()
        current_method = self.method_filter.get()
        current_status = self.status_filter.get()

        self.type_filter.configure(values=types)
        self.method_filter.configure(values=methods)
        self.status_filter.configure(values=statuses)

        self.type_filter.set(current_type if current_type in types else "All")
        self.method_filter.set(current_method if current_method in methods else "All")
        self.status_filter.set(current_status if current_status in statuses else "All")

    # Return the result set that matches the currently selected filters.
    def _get_filtered_records(self) -> list[dict[str, object]]:
        """Filter the full result set according to the sidebar selections."""
        selected_type = self.type_filter.get()
        selected_method = self.method_filter.get()
        selected_status = self.status_filter.get()

        visible: list[dict[str, object]] = []
        for record in self.records:
            status_value = record.get("status_code")

            if selected_type != "All" and record.get("type") != selected_type:
                continue
            if selected_method != "All" and record.get("method") != selected_method:
                continue
            if selected_status == "Unknown" and status_value is not None:
                continue
            if selected_status not in {"All", "Unknown"} and str(status_value) != selected_status:
                continue

            visible.append(record)
        return visible

    # Apply the active filter controls to the table view.
    def apply_filters(self) -> None:
        """Update the results table with only the currently visible records."""
        visible = self._get_filtered_records()
        self.table.set_rows(visible)
        self.stats_label.configure(text=f"Endpoints: {len(self.records)} | Visible: {len(visible)}")

    # Reset all filters back to their default values.
    def reset_filters(self) -> None:
        """Restore the sidebar filters to their default all-inclusive state."""
        self.type_filter.set("All")
        self.method_filter.set("All")
        self.status_filter.set("All")
        self.apply_filters()

    # Export the current visible results to the selected output format.
    def export_results(self, export_format: str) -> None:
        """Save the filtered result set to CSV, JSON, or TXT."""
        visible = self._get_filtered_records()
        if not visible:
            messagebox.showinfo("Nothing to export", "No results are available for export yet.")
            return

        extension = export_format.lower()
        file_path = filedialog.asksaveasfilename(
            defaultextension=f".{extension}",
            filetypes=[(f"{extension.upper()} files", f"*.{extension}"), ("All files", "*.*")],
            initialfile=f"endpoints_export.{extension}",
        )
        if not file_path:
            return

        # Dispatch to the matching exporter based on the selected format.
        if extension == "csv":
            export_to_csv(file_path, visible)
        elif extension == "json":
            export_to_json(file_path, visible)
        else:
            export_to_txt(file_path, visible)

        messagebox.showinfo("Export complete", f"Saved {len(visible)} records to:\n{file_path}")

    # Change the application appearance between dark and light modes.
    def set_theme(self, mode: str) -> None:
        """Switch the dashboard theme and restyle compatible widgets."""
        self.current_theme = mode
        self.palette = apply_theme(self, mode)
