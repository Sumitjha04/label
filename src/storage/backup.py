"""Offline backup and restore for local OfficeLabel Pro database."""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from src.constants import APP_NAME, APP_VERSION


def create_backup_archive(db_path: Path, destination_zip: str | Path) -> Path:
    """Create a verified offline backup archive (.zip) of the SQLite database."""
    dest = Path(destination_zip)
    dest.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_db = Path(tmp_dir) / "officelabel.db"
        # Use SQLite online backup API so WAL transactions are cleanly checkpointed
        src_conn = sqlite3.connect(str(db_path))
        dst_conn = sqlite3.connect(str(tmp_db))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        manifest = {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "schema_tables": ["templates", "mapping_profiles", "projects", "app_settings"],
        }
        manifest_path = Path(tmp_dir) / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_db, arcname="officelabel.db")
            zf.write(manifest_path, arcname="manifest.json")

    return dest


def restore_backup_archive(backup_zip: str | Path, target_db_path: Path) -> None:
    """Validate and restore an offline backup archive over the target SQLite database."""
    src_zip = Path(backup_zip)
    if not src_zip.exists() or not zipfile.is_zipfile(src_zip):
        raise ValueError("Selected file is not a valid backup archive.")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        with zipfile.ZipFile(src_zip, "r") as zf:
            names = set(zf.namelist())
            if "officelabel.db" not in names or "manifest.json" not in names:
                raise ValueError("Backup archive is missing required database or manifest files.")
            zf.extract("officelabel.db", path=tmp_path)
            zf.extract("manifest.json", path=tmp_path)

        extracted_db = tmp_path / "officelabel.db"
        # Verify integrity and required tables
        conn = sqlite3.connect(str(extracted_db))
        try:
            integrity = conn.execute("PRAGMA integrity_check;").fetchone()
            if not integrity or integrity[0] != "ok":
                raise ValueError("Backup database failed integrity verification.")
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            required = {"templates", "mapping_profiles", "projects"}
            if not required.issubset(tables):
                raise ValueError("Backup database does not contain valid OfficeLabel Pro tables.")
        finally:
            conn.close()

        # Keep a safety copy of current DB before overwriting
        if target_db_path.exists():
            safety_path = target_db_path.with_suffix(".db.pre_restore.bak")
            src_safety = sqlite3.connect(str(target_db_path))
            dst_safety = sqlite3.connect(str(safety_path))
            try:
                src_safety.backup(dst_safety)
            finally:
                dst_safety.close()
                src_safety.close()

        # Restore using SQLite online backup API so active WAL handles never fail on Windows
        src_conn = sqlite3.connect(str(extracted_db))
        dst_conn = sqlite3.connect(str(target_db_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
