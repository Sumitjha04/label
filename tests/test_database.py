"""Tests for SQLite database storage, duplicate-name protection, and backup/restore."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.models.project import ColumnMappingProfile, Project
from src.models.template import LabelTemplate
from src.storage.backup import create_backup_archive, restore_backup_archive
from src.storage.database import DatabaseManager


def test_builtin_templates_seeded(temp_db: DatabaseManager) -> None:
    templates = temp_db.list_templates()
    assert len(templates) >= 5
    names = [t.name for t in templates]
    assert any("A4 Address Labels 2x7" in n for n in names)


def test_template_crud_and_duplicate(temp_db: DatabaseManager) -> None:
    tpl = LabelTemplate(name="Custom Dispatch 4x2")
    temp_db.save_template(tpl)

    loaded = temp_db.get_template(tpl.template_id)
    assert loaded is not None
    assert loaded.name == "Custom Dispatch 4x2"

    dup = temp_db.duplicate_template(tpl.template_id)
    assert dup is not None
    assert dup.template_id != tpl.template_id
    assert "Copy" in dup.name

    assert temp_db.delete_template(dup.template_id) is True
    assert temp_db.get_template(dup.template_id) is None


def test_project_crud_prevent_accidental_overwrite_and_backup_restore(
    temp_db: DatabaseManager, tmp_path: Path
) -> None:
    proj = Project(name="Q4 Client Mailing")
    temp_db.save_project(proj, allow_overwrite=False)

    # Attempting to save a DIFFERENT project with same name and allow_overwrite=False must fail
    colliding = Project(name="Q4 Client Mailing")
    with pytest.raises(ValueError, match="already exists"):
        temp_db.save_project(colliding, allow_overwrite=False)

    # Duplicate project gets unique name
    copy_proj = temp_db.duplicate_project(proj.project_id)
    assert copy_proj is not None
    assert copy_proj.project_id != proj.project_id
    assert copy_proj.name != proj.name

    # Mapping profile CRUD
    prof = ColumnMappingProfile(
        name="Corporate Standard",
        mappings={"Full Name": "Contact Name"},
        custom_fields=["Division"],
    )
    temp_db.save_mapping_profile(prof)
    assert len(temp_db.list_mapping_profiles()) == 1

    # Backup & Restore
    backup_zip = tmp_path / "backup.olpbackup"
    create_backup_archive(temp_db.db_path, backup_zip)
    assert backup_zip.exists()

    # Delete all projects then restore
    temp_db.delete_all_projects()
    assert len(temp_db.list_projects()) == 0

    restore_backup_archive(backup_zip, temp_db.db_path)
    restored_projects = temp_db.list_projects()
    assert len(restored_projects) == 2
