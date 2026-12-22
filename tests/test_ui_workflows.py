"""Offscreen PySide6 end-to-end UI workflow tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from src.models.project import Project
from src.models.template import LabelTemplate, PageSettings, build_default_elements
from src.storage.database import DatabaseManager
from src.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    return app


def test_full_office_workflow_ui(
    qapp, monkeypatch, temp_db: DatabaseManager, sample_multi_sheet_xlsx: Path, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: QMessageBox.StandardButton.Ok)
    win = MainWindow(db=temp_db)

    # Create project programmatically and open it in UI
    ps = PageSettings()
    tpl = LabelTemplate(
        name="Test A4 2x7",
        page_settings=ps,
        elements=build_default_elements(ps.label_width_mm, ps.label_height_mm),
    )
    proj = Project(name="Office Workflow Test", template=tpl)
    temp_db.save_project(proj)
    win.open_project(proj.project_id)

    # Import Excel sheet via ImportAndMappingPage
    win.navigate_to(win.PAGE_IMPORT)
    win.import_page._load_file_and_sheet(str(sample_multi_sheet_xlsx), "Corporate Clients")
    assert len(win.active_project.contacts) == 35
    assert win.import_page.data_table.rowCount() == 35

    # Generate labels
    win.import_page.apply_and_generate()
    assert len(win.active_project.labels) == 35

    # Switch to Label Editor and test Individual vs Global editing
    win.navigate_to(win.PAGE_EDITOR)
    win.editor_page._set_editing_mode(False)
    win.editor_page.text_edit.setPlainText("Direct Individual Edit")
    assert win.active_project.labels[0].has_custom_override is True

    # Global edit
    win.editor_page._set_editing_mode(True)
    win.editor_page.font_combo.setCurrentText("Arial")
    assert win.active_project.template.elements[0].font_family == "Arial"

    # Switch to Preview & verify page count
    win.navigate_to(win.PAGE_PREVIEW)
    assert "Page 1 of 3" in win.preview_page.page_status_label.text()

    # Dashboard metrics reflect project & labels
    win.navigate_to(win.PAGE_DASHBOARD)
    assert win.dashboard_page.card_projects.value_label.text() == "1"
    assert win.dashboard_page.card_labels.value_label.text() == "35"

    # Template Designer mm editing & saving
    win.navigate_to(win.PAGE_TEMPLATES)
    assert win.templates_page.template_list.count() >= 5
    win.templates_page.lbl_w_spin.setValue(98.5)
    assert win.templates_page._current_template.page_settings.label_width_mm == 98.5

    # Projects page lists active project and supports duplicate
    win.navigate_to(win.PAGE_PROJECTS)
    assert win.projects_page.table.rowCount() == 1
    win.projects_page.table.selectRow(0)
    win.projects_page._duplicate_selected()
    assert win.projects_page.table.rowCount() == 2

    # Zero-modal direct navigation to Import auto-creates project if none active
    win.active_project = None
    win.navigate_to(win.PAGE_IMPORT)
    assert win.active_project is not None
    win.import_page._load_file_and_sheet(str(sample_multi_sheet_xlsx), "Corporate Clients")
    assert len(win.active_project.labels) == 35

    # Switching single worksheet from multi-sheet master workbook immediately loads that sheet
    win.import_page.sheet_combo.blockSignals(True)
    win.import_page.sheet_combo.clear()
    win.import_page.sheet_combo.addItems(["Corporate Clients", "Regional Vendors"])
    win.import_page.sheet_combo.blockSignals(False)
    win.import_page.sheet_combo.setCurrentText("Regional Vendors")
    assert win.active_project.source_sheet_name == "Regional Vendors"
    assert len(win.active_project.contacts) == 2
    assert len(win.active_project.labels) == 2

    # Direct PDF export from Import page
    out_pdf = tmp_path / "direct_from_import.pdf"
    monkeypatch.setattr(
        "src.ui.pages.import_page.QFileDialog.getSaveFileName",
        lambda *a, **kw: (str(out_pdf), "PDF Document (*.pdf)"),
    )
    win.import_page.generate_and_export_pdf()
    assert out_pdf.exists() and out_pdf.stat().st_size > 1000

    win.close()
