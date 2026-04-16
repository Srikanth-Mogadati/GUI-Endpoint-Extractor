"""Reusable dashboard widgets used by the main application window."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk


class EndpointTable(ctk.CTkFrame):
    """Display discovered endpoints in a sortable, scrollable table."""

    # Build the table container and tree view columns.
    def __init__(self, master, **kwargs) -> None:
        """Create the endpoint table widget."""
        super().__init__(master, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Add a section title above the results table.
        title = ctk.CTkLabel(self, text="Discovered Endpoints", font=ctk.CTkFont(size=18, weight="bold"))
        title.grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))

        # Create the tree view inside a frame with a matching scrollbar.
        container = tk.Frame(self, bd=0, highlightthickness=0)
        container.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.columns = ("endpoint", "method", "status_code", "response_size", "type")
        self.tree = ttk.Treeview(container, columns=self.columns, show="headings")
        self.tree.grid(row=0, column=0, sticky="nsew")

        # Configure the column headings and default widths.
        headings = {
            "endpoint": ("Endpoint", 420),
            "method": ("Method", 90),
            "status_code": ("Status Code", 100),
            "response_size": ("Response Size", 110),
            "type": ("Type", 100),
        }
        for column, (label, width) in headings.items():
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, anchor="w")

        # Attach a vertical scrollbar for long result sets.
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

    # Remove every row from the results table.
    def clear(self) -> None:
        """Delete all currently displayed rows."""
        for item in self.tree.get_children():
            self.tree.delete(item)

    # Replace the table rows with a fresh set of records.
    def set_rows(self, rows: list[dict[str, object]]) -> None:
        """Render a complete list of endpoint rows in the table."""
        self.clear()
        for row in rows:
            self.append_row(row)

    # Add a single endpoint row to the table view.
    def append_row(self, record: dict[str, object]) -> None:
        """Insert one endpoint record into the table."""
        values = (
            record.get("endpoint", ""),
            record.get("method", ""),
            record.get("status_code", ""),
            record.get("response_size", ""),
            record.get("type", ""),
        )
        self.tree.insert("", "end", values=values)


class LogPanel(ctk.CTkFrame):
    """Show a live crawl log with timestamped status updates."""

    # Build the scrolling text area used for crawl logs.
    def __init__(self, master, **kwargs) -> None:
        """Create the logging panel widget."""
        super().__init__(master, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Add a section title above the crawl log.
        title = ctk.CTkLabel(self, text="Crawl Log", font=ctk.CTkFont(size=18, weight="bold"))
        title.grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))

        # Create the read-only text box that receives live log messages.
        self.textbox = ctk.CTkTextbox(self, wrap="word", height=180)
        self.textbox.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.textbox.configure(state="disabled")

    # Append a new line to the live crawl log panel.
    def append(self, message: str) -> None:
        """Add a log line and automatically scroll to the end."""
        self.textbox.configure(state="normal")
        self.textbox.insert("end", f"{message}\n")
        self.textbox.see("end")
        self.textbox.configure(state="disabled")

    # Clear the current crawl log output.
    def clear(self) -> None:
        """Remove all log lines from the panel."""
        self.textbox.configure(state="normal")
        self.textbox.delete("1.0", "end")
        self.textbox.configure(state="disabled")
