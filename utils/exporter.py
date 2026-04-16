"""Export helpers for writing crawl results to disk."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable, Mapping


# Define a stable export column order across all output formats.
EXPORT_FIELDS = ["endpoint", "method", "status_code", "response_size", "type", "source"]


# Normalize records so every exporter writes consistent fields.
def normalize_records(records: Iterable[Mapping[str, object]]) -> list[dict[str, object]]:
    """Convert arbitrary record mappings into a stable export schema."""
    normalized: list[dict[str, object]] = []
    for record in records:
        normalized.append({field: record.get(field, "") for field in EXPORT_FIELDS})
    return normalized


# Write the extracted endpoints to a CSV file.
def export_to_csv(file_path: str, records: Iterable[Mapping[str, object]]) -> Path:
    """Export records to a CSV file and return the written path."""
    path = Path(file_path)
    rows = normalize_records(records)

    # Ensure the destination directory exists before writing the file.
    path.parent.mkdir(parents=True, exist_ok=True)

    # Serialize the records using UTF-8 CSV output.
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=EXPORT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    return path


# Write the extracted endpoints to a JSON file.
def export_to_json(file_path: str, records: Iterable[Mapping[str, object]]) -> Path:
    """Export records to a JSON file and return the written path."""
    path = Path(file_path)
    rows = normalize_records(records)

    # Ensure the destination directory exists before writing the file.
    path.parent.mkdir(parents=True, exist_ok=True)

    # Serialize the records using readable, indented JSON.
    with path.open("w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2, ensure_ascii=False)

    return path


# Write the extracted endpoints to a plain-text report.
def export_to_txt(file_path: str, records: Iterable[Mapping[str, object]]) -> Path:
    """Export records to a text file and return the written path."""
    path = Path(file_path)
    rows = normalize_records(records)

    # Ensure the destination directory exists before writing the file.
    path.parent.mkdir(parents=True, exist_ok=True)

    # Serialize the records in a human-friendly, line-based format.
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                f"[{row['type']}] {row['method']} {row['endpoint']} | "
                f"status={row['status_code']} | size={row['response_size']} | source={row['source']}\n"
            )

    return path
