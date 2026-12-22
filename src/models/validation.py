"""Input validation helpers for filenames, dimensions, and spreadsheets."""

from __future__ import annotations

import os
from pathlib import Path

SUPPORTED_SPREADSHEET_EXTENSIONS = {".xlsx", ".xlsm", ".xls", ".csv"}


def validate_spreadsheet_path(path_str: str) -> tuple[bool, str]:
    """Verify that the selected file exists, is readable, and has a supported extension."""
    if not path_str or not path_str.strip():
        return False, "No file path was provided."
    path = Path(path_str)
    if not path.exists():
        return False, f"File does not exist: {path_str}"
    if not path.is_file():
        return False, f"Selected path is not a file: {path_str}"
    if path.stat().st_size == 0:
        return False, "The selected file is empty (0 bytes)."
    ext = path.suffix.lower()
    if ext not in SUPPORTED_SPREADSHEET_EXTENSIONS:
        return False, (
            f"Unsupported file type '{ext}'. Supported formats: .xlsx, .xlsm, .xls, .csv"
        )
    if not os.access(path, os.R_OK):
        return False, f"Permission denied when reading file: {path_str}"
    return True, ""


def sanitize_project_name(name: str) -> str:
    """Clean a project or template name."""
    cleaned = " ".join(name.strip().split())
    return cleaned or "Untitled Project"
