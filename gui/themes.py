"""Theme definitions and styling helpers for the dashboard UI."""

from __future__ import annotations

from tkinter import ttk

import customtkinter as ctk


# Define the dark and light color palettes used across the application.
THEMES: dict[str, dict[str, str]] = {
    "Dark": {
        "bg": "#0f172a",
        "panel": "#111827",
        "panel_alt": "#1f2937",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "accent": "#3b82f6",
    },
    "Light": {
        "bg": "#f3f4f6",
        "panel": "#ffffff",
        "panel_alt": "#e5e7eb",
        "text": "#111827",
        "muted": "#475569",
        "accent": "#2563eb",
    },
}


# Apply the selected theme to CustomTkinter and ttk widgets.
def apply_theme(root, mode: str) -> dict[str, str]:
    """Apply the requested appearance mode and return its color palette."""
    palette = THEMES.get(mode, THEMES["Dark"])

    # Update the CustomTkinter appearance for the entire application.
    ctk.set_appearance_mode(mode.lower())
    ctk.set_default_color_theme("blue")

    # Style the ttk treeview so it matches the dashboard palette.
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        "Treeview",
        background=palette["panel"],
        fieldbackground=palette["panel"],
        foreground=palette["text"],
        borderwidth=0,
        rowheight=28,
    )
    style.map("Treeview", background=[("selected", palette["accent"])])
    style.configure(
        "Treeview.Heading",
        background=palette["panel_alt"],
        foreground=palette["text"],
        relief="flat",
    )
    return palette
