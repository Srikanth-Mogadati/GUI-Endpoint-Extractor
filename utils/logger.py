"""Logging helpers for the Endpoint Extractor application."""

from __future__ import annotations

import logging
from pathlib import Path


# Create and configure the shared application logger.
def configure_logging(log_file: str = "endpoint_extractor.log") -> logging.Logger:
    """Return a configured logger instance for the application."""
    logger = logging.getLogger("endpoint_extractor")

    # Avoid adding duplicate handlers when the app is reopened or re-imported.
    if logger.handlers:
        return logger

    # Set the base log level for both file and console output.
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Ensure the log directory exists before writing the log file.
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Build a consistent formatter for all log messages.
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Stream logs to the terminal for local debugging.
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    # Persist logs to disk for later inspection.
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)

    # Register both handlers on the shared logger.
    logger.addHandler(stream_handler)
    logger.addHandler(file_handler)
    return logger
