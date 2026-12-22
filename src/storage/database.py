"""SQLite persistence layer for templates, mapping profiles, and projects."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.constants import APP_DATA_DIR_NAME
from src.models.project import ColumnMappingProfile, Project
from src.models.template import LabelTemplate, get_builtin_templates, new_id


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_default_db_path() -> Path:
    """Return writable per-user local AppData database path on Windows."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / "AppData" / "Local"
    data_dir = base / APP_DATA_DIR_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "officelabel.db"


class DatabaseManager:
    """Thread-safe local SQLite storage manager."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else get_default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_builtin_templates()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS templates (
                    template_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    is_builtin INTEGER NOT NULL DEFAULT 0,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mapping_profiles (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    source_file_path TEXT DEFAULT '',
                    source_sheet_name TEXT DEFAULT '',
                    template_id TEXT DEFAULT '',
                    contact_count INTEGER NOT NULL DEFAULT 0,
                    label_count INTEGER NOT NULL DEFAULT 0,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_opened_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def _seed_builtin_templates(self) -> None:
        """Ensure built-in commercial label templates exist and update old 2x6 default dimensions."""
        now = utc_now_iso()
        with self._connect() as conn:
            existing_rows = {
                row["template_id"]: row["data_json"]
                for row in conn.execute("SELECT template_id, data_json FROM templates").fetchall()
            }
            for tpl in get_builtin_templates():
                if tpl.template_id not in existing_rows:
                    tpl.created_at = now
                    tpl.updated_at = now
                    conn.execute(
                        """
                        INSERT INTO templates (
                            template_id, name, description, is_builtin,
                            data_json, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tpl.template_id,
                            tpl.name,
                            tpl.description,
                            1,
                            json.dumps(tpl.to_dict()),
                            now,
                            now,
                        ),
                    )
                elif tpl.template_id == "builtin_a4_2x6_exec":
                    old_tpl = LabelTemplate.from_dict(json.loads(existing_rows[tpl.template_id]))
                    if (
                        abs(old_tpl.page_settings.label_width_mm - 93.0) < 0.01
                        and abs(old_tpl.page_settings.label_height_mm - 40.0) < 0.01
                    ):
                        tpl.created_at = old_tpl.created_at or now
                        tpl.updated_at = now
                        conn.execute(
                            """
                            UPDATE templates SET name = ?, description = ?, data_json = ?, updated_at = ?
                            WHERE template_id = ?
                            """,
                            (
                                tpl.name,
                                tpl.description,
                                json.dumps(tpl.to_dict()),
                                now,
                                tpl.template_id,
                            ),
                        )

            # Upgrade existing projects still holding the old 93.0 x 40.0 builtin_a4_2x6_exec snapshot
            exec_tpl = next(
                (t for t in get_builtin_templates() if t.template_id == "builtin_a4_2x6_exec"),
                None,
            )
            if exec_tpl:
                proj_rows = conn.execute(
                    "SELECT project_id, data_json FROM projects WHERE template_id = 'builtin_a4_2x6_exec'"
                ).fetchall()
                for prow in proj_rows:
                    proj = Project.from_dict(json.loads(prow["data_json"]))
                    if (
                        abs(proj.template.page_settings.label_width_mm - 93.0) < 0.01
                        and abs(proj.template.page_settings.label_height_mm - 40.0) < 0.01
                    ):
                        proj.template.name = exec_tpl.name
                        proj.template.page_settings = exec_tpl.page_settings
                        proj.template.padding_top_mm = exec_tpl.padding_top_mm
                        proj.template.padding_bottom_mm = exec_tpl.padding_bottom_mm
                        proj.template.padding_left_mm = exec_tpl.padding_left_mm
                        proj.template.padding_right_mm = exec_tpl.padding_right_mm
                        for el, new_el in zip(proj.template.elements, exec_tpl.elements):
                            el.x_mm = new_el.x_mm
                            el.width_mm = new_el.width_mm
                        conn.execute(
                            "UPDATE projects SET data_json = ?, updated_at = ? WHERE project_id = ?",
                            (json.dumps(proj.to_dict()), now, proj.project_id),
                        )

    # ------------------------------------------------------------------
    # Dashboard & Summary Statistics
    # ------------------------------------------------------------------
    def get_dashboard_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            proj_row = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(label_count), 0) AS total_labels FROM projects"
            ).fetchone()
            tpl_row = conn.execute("SELECT COUNT(*) AS cnt FROM templates").fetchone()
            map_row = conn.execute("SELECT COUNT(*) AS cnt FROM mapping_profiles").fetchone()
            return {
                "total_projects": int(proj_row["cnt"]),
                "total_labels": int(proj_row["total_labels"]),
                "total_templates": int(tpl_row["cnt"]),
                "total_mapping_profiles": int(map_row["cnt"]),
            }

    # ------------------------------------------------------------------
    # Templates CRUD
    # ------------------------------------------------------------------
    def list_templates(self) -> list[LabelTemplate]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT data_json FROM templates ORDER BY is_builtin DESC, name COLLATE NOCASE ASC"
            ).fetchall()
        return [LabelTemplate.from_dict(json.loads(r["data_json"])) for r in rows]

    def get_template(self, template_id: str) -> LabelTemplate | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT data_json FROM templates WHERE template_id = ?",
                (template_id,),
            ).fetchone()
        if not row:
            return None
        return LabelTemplate.from_dict(json.loads(row["data_json"]))

    def template_name_exists(self, name: str, exclude_id: str | None = None) -> bool:
        with self._connect() as conn:
            if exclude_id:
                row = conn.execute(
                    "SELECT 1 FROM templates WHERE LOWER(name) = LOWER(?) AND template_id != ?",
                    (name.strip(), exclude_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT 1 FROM templates WHERE LOWER(name) = LOWER(?)",
                    (name.strip(),),
                ).fetchone()
        return row is not None

    def save_template(self, template: LabelTemplate) -> LabelTemplate:
        now = utc_now_iso()
        if not template.template_id:
            template.template_id = new_id("tpl")
        if not template.created_at:
            template.created_at = now
        template.updated_at = now
        payload = json.dumps(template.to_dict())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO templates (
                    template_id, name, description, is_builtin,
                    data_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(template_id) DO UPDATE SET
                    name = excluded.name,
                    description = excluded.description,
                    is_builtin = excluded.is_builtin,
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (
                    template.template_id,
                    template.name.strip(),
                    template.description,
                    1 if template.is_builtin else 0,
                    payload,
                    template.created_at,
                    template.updated_at,
                ),
            )
        return template

    def duplicate_template(self, template_id: str, new_name: str | None = None) -> LabelTemplate | None:
        original = self.get_template(template_id)
        if not original:
            return None
        base_name = new_name.strip() if new_name else f"{original.name} (Copy)"
        candidate = base_name
        idx = 2
        while self.template_name_exists(candidate):
            candidate = f"{base_name} {idx}"
            idx += 1
        cloned = original.clone(new_name=candidate, new_id_flag=True)
        cloned.created_at = utc_now_iso()
        return self.save_template(cloned)

    def delete_template(self, template_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM templates WHERE template_id = ?",
                (template_id,),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Column Mapping Profiles CRUD
    # ------------------------------------------------------------------
    def list_mapping_profiles(self) -> list[ColumnMappingProfile]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT data_json FROM mapping_profiles ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
        return [ColumnMappingProfile.from_dict(json.loads(r["data_json"])) for r in rows]

    def save_mapping_profile(self, profile: ColumnMappingProfile) -> ColumnMappingProfile:
        now = utc_now_iso()
        if not profile.profile_id:
            profile.profile_id = new_id("map")
        if not profile.created_at:
            profile.created_at = now
        profile.updated_at = now
        payload = json.dumps(profile.to_dict())
        with self._connect() as conn:
            # If name matches an existing profile with a different ID, update that row cleanly
            existing = conn.execute(
                "SELECT profile_id FROM mapping_profiles WHERE LOWER(name) = LOWER(?)",
                (profile.name.strip(),),
            ).fetchone()
            if existing and existing["profile_id"] != profile.profile_id:
                profile.profile_id = existing["profile_id"]
                payload = json.dumps(profile.to_dict())
            conn.execute(
                """
                INSERT INTO mapping_profiles (
                    profile_id, name, data_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    name = excluded.name,
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at
                """,
                (
                    profile.profile_id,
                    profile.name.strip(),
                    payload,
                    profile.created_at,
                    profile.updated_at,
                ),
            )
        return profile

    def delete_mapping_profile(self, profile_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM mapping_profiles WHERE profile_id = ?",
                (profile_id,),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Projects CRUD
    # ------------------------------------------------------------------
    def list_projects(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Return lightweight project summaries ordered by last_opened_at descending."""
        sql = """
            SELECT project_id, name, description, source_file_path, source_sheet_name,
                   template_id, contact_count, label_count, created_at, updated_at, last_opened_at
            FROM projects
            ORDER BY last_opened_at DESC, updated_at DESC
        """
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        with self._connect() as conn:
            rows = conn.execute(sql).fetchall()
        return [dict(r) for r in rows]

    def project_name_exists(self, name: str, exclude_id: str | None = None) -> bool:
        with self._connect() as conn:
            if exclude_id:
                row = conn.execute(
                    "SELECT 1 FROM projects WHERE LOWER(name) = LOWER(?) AND project_id != ?",
                    (name.strip(), exclude_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT 1 FROM projects WHERE LOWER(name) = LOWER(?)",
                    (name.strip(),),
                ).fetchone()
        return row is not None

    def unique_project_name(self, base_name: str) -> str:
        candidate = base_name.strip() or "Untitled Label Project"
        if not self.project_name_exists(candidate):
            return candidate
        idx = 2
        while self.project_name_exists(f"{candidate} ({idx})"):
            idx += 1
        return f"{candidate} ({idx})"

    def get_project(self, project_id: str, touch_opened: bool = False) -> Project | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT data_json FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if not row:
                return None
            project = Project.from_dict(json.loads(row["data_json"]))
            if touch_opened:
                now = utc_now_iso()
                project.last_opened_at = now
                conn.execute(
                    "UPDATE projects SET last_opened_at = ?, data_json = ? WHERE project_id = ?",
                    (now, json.dumps(project.to_dict()), project_id),
                )
            return project

    def save_project(self, project: Project, allow_overwrite: bool = True) -> Project:
        now = utc_now_iso()
        if not project.project_id:
            project.project_id = new_id("prj")
        if not project.created_at:
            project.created_at = now
        if not project.last_opened_at:
            project.last_opened_at = now
        project.updated_at = now

        if not allow_overwrite and self.project_name_exists(project.name, exclude_id=project.project_id):
            raise ValueError(f"A project named '{project.name}' already exists.")

        contact_count = len(project.contacts)
        label_count = len(project.active_labels())
        payload = json.dumps(project.to_dict())

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    project_id, name, description, source_file_path, source_sheet_name,
                    template_id, contact_count, label_count, data_json,
                    created_at, updated_at, last_opened_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    name = excluded.name,
                    description = excluded.description,
                    source_file_path = excluded.source_file_path,
                    source_sheet_name = excluded.source_sheet_name,
                    template_id = excluded.template_id,
                    contact_count = excluded.contact_count,
                    label_count = excluded.label_count,
                    data_json = excluded.data_json,
                    updated_at = excluded.updated_at,
                    last_opened_at = excluded.last_opened_at
                """,
                (
                    project.project_id,
                    project.name.strip(),
                    project.description,
                    project.source_file_path,
                    project.source_sheet_name,
                    project.template_id,
                    contact_count,
                    label_count,
                    payload,
                    project.created_at,
                    project.updated_at,
                    project.last_opened_at,
                ),
            )
        return project

    def duplicate_project(self, project_id: str, new_name: str | None = None) -> Project | None:
        original = self.get_project(project_id)
        if not original:
            return None
        copy_proj = Project.from_dict(original.to_dict())
        copy_proj.project_id = new_id("prj")
        copy_proj.name = self.unique_project_name(new_name or f"{original.name} (Copy)")
        now = utc_now_iso()
        copy_proj.created_at = now
        copy_proj.updated_at = now
        copy_proj.last_opened_at = now
        for lbl in copy_proj.labels:
            lbl.project_id = copy_proj.project_id
        return self.save_project(copy_proj)

    def clear_project_imported_data(self, project_id: str) -> Project | None:
        """Delete imported contacts, mappings, and generated labels from a project while keeping its shell/template."""
        proj = self.get_project(project_id)
        if not proj:
            return None
        proj.source_file_path = ""
        proj.source_sheet_name = ""
        proj.source_columns = []
        proj.column_mappings = {}
        proj.contacts = []
        proj.labels = []
        return self.save_project(proj)

    def delete_project(self, project_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM projects WHERE project_id = ?",
                (project_id,),
            )
            return cur.rowcount > 0

    def delete_all_projects(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM projects")
            return cur.rowcount

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
