"""Tests verifying exact PDF physical measurements, multi-page export, scopes, and scaling."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication

from src.constants import PT_TO_MM
from src.models.project import Project
from src.models.template import LabelTemplate, PageSettings, build_default_elements
from src.services.excel_importer import (
    apply_mappings_to_contacts,
    load_spreadsheet,
    suggest_column_mappings,
)
from src.services.label_generator import generate_labels_for_project
from src.services.pdf_exporter import PdfExportOptions, export_labels_to_pdf
from src.services.print_service import configure_printer_for_template, render_labels_to_printer


def test_pdf_preserves_exact_a4_and_custom_dimensions(
    sample_multi_sheet_xlsx: Path, tmp_path: Path
) -> None:
    imp = load_spreadsheet(str(sample_multi_sheet_xlsx), "Corporate Clients")
    mappings = suggest_column_mappings(imp.columns)
    apply_mappings_to_contacts(imp.contacts, mappings)

    ps = PageSettings()  # A4 Portrait 2x7 = 14 labels/page
    tpl = LabelTemplate(
        page_settings=ps,
        elements=build_default_elements(ps.label_width_mm, ps.label_height_mm),
    )
    proj = Project(name="A4 Multi-Page", template=tpl, contacts=imp.contacts)
    labels = generate_labels_for_project(proj, auto_fit_long_text=True)
    assert len(labels) == 35

    # Export all 35 labels -> 3 pages on 14-up A4
    pdf_all = tmp_path / "all_a4.pdf"
    pages = export_labels_to_pdf(pdf_all, proj.template, proj.labels, PdfExportOptions(scope="all"))
    assert pages == 3

    reader = PdfReader(str(pdf_all))
    assert len(reader.pages) == 3
    box = reader.pages[0].mediabox
    width_mm = float(box.width) * PT_TO_MM
    height_mm = float(box.height) * PT_TO_MM
    assert abs(width_mm - 210.0) < 0.05
    assert abs(height_mm - 297.0) < 0.05

    page1_text = reader.pages[0].extract_text()
    assert "Eleanor Vance-Montgomery" in page1_text
    assert "06061" in page1_text

    # Export selected subset (2 labels -> 1 page)
    pdf_sel = tmp_path / "selected.pdf"
    sel_ids = {labels[0].label_id, labels[2].label_id}
    pages_sel = export_labels_to_pdf(
        pdf_sel,
        proj.template,
        proj.labels,
        PdfExportOptions(scope="selected", selected_label_ids=sel_ids),
    )
    assert pages_sel == 1
    sel_text = PdfReader(str(pdf_sel)).pages[0].extract_text()
    assert "Marcus Sterling" in sel_text

    # Export individual label with custom Landscape paper size
    pdf_indiv = tmp_path / "individual_custom_landscape.pdf"
    pages_ind = export_labels_to_pdf(
        pdf_indiv,
        proj.template,
        proj.labels,
        PdfExportOptions(
            scope="individual",
            individual_label_id=labels[2].label_id,
            override_page_size_name="Custom",
            override_custom_width_mm=150.0,
            override_custom_height_mm=220.0,
            override_orientation="Landscape",
        ),
    )
    assert pages_ind == 1
    ind_box = PdfReader(str(pdf_indiv)).pages[0].mediabox
    assert abs(float(ind_box.width) * PT_TO_MM - 220.0) < 0.05
    assert abs(float(ind_box.height) * PT_TO_MM - 150.0) < 0.05


def test_pdf_different_label_dimensions_and_start_slot(
    sample_multi_sheet_xlsx: Path, tmp_path: Path
) -> None:
    imp = load_spreadsheet(str(sample_multi_sheet_xlsx), "Corporate Clients")
    mappings = suggest_column_mappings(imp.columns)
    apply_mappings_to_contacts(imp.contacts, mappings)

    # 3x8 A4 (24 labels per page) -> 35 labels = 2 pages
    ps_24 = PageSettings(
        page_size_name="A4",
        orientation="Portrait",
        margin_top_mm=12.9,
        margin_bottom_mm=12.9,
        margin_left_mm=7.2,
        margin_right_mm=7.2,
        columns=3,
        rows=8,
        label_width_mm=63.5,
        label_height_mm=33.9,
        horizontal_gap_mm=2.5,
        vertical_gap_mm=0.0,
    )
    tpl_24 = LabelTemplate(
        page_settings=ps_24,
        elements=build_default_elements(ps_24.label_width_mm, ps_24.label_height_mm),
    )
    proj = Project(name="A4 24-up", template=tpl_24, contacts=imp.contacts)
    labels = generate_labels_for_project(proj, auto_fit_long_text=True)

    pdf_24 = tmp_path / "a4_24up.pdf"
    pages_24 = export_labels_to_pdf(pdf_24, proj.template, labels, PdfExportOptions(scope="all"))
    assert pages_24 == 2

    # Letter 3x10 (30 labels per page) with start_slot_index=6 -> 6 + 35 = 41 slots -> 2 pages
    pdf_letter = tmp_path / "letter_30up.pdf"
    pages_let = export_labels_to_pdf(
        pdf_letter,
        proj.template,
        labels,
        PdfExportOptions(
            scope="all",
            override_page_size_name="Letter",
            start_slot_index=6,
            draw_cut_guides=True,
        ),
    )
    assert pages_let == 2
    box = PdfReader(str(pdf_letter)).pages[0].mediabox
    assert abs(float(box.width) * PT_TO_MM - 215.9) < 0.05
    assert abs(float(box.height) * PT_TO_MM - 279.4) < 0.05


def test_direct_printer_rendering_exact_pages_and_a4(
    sample_multi_sheet_xlsx: Path, tmp_path: Path
) -> None:
    app = QApplication.instance() or QApplication([])
    assert app is not None
    imp = load_spreadsheet(str(sample_multi_sheet_xlsx), "Corporate Clients")
    mappings = suggest_column_mappings(imp.columns)
    apply_mappings_to_contacts(imp.contacts, mappings)

    ps = PageSettings()
    tpl = LabelTemplate(
        page_settings=ps,
        elements=build_default_elements(ps.label_width_mm, ps.label_height_mm),
    )
    proj = Project(name="Direct Print Test", template=tpl, contacts=imp.contacts)
    labels = generate_labels_for_project(proj, auto_fit_long_text=True)

    out_pdf = tmp_path / "qprinter_output.pdf"
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(out_pdf))
    opts = PdfExportOptions(scope="all")
    configure_printer_for_template(printer, proj.template, opts)
    pages = render_labels_to_printer(printer, proj.template, labels, opts)
    assert pages == 3

    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) == 3
    box = reader.pages[0].mediabox
    assert abs(float(box.width) * PT_TO_MM - 210.0) < 0.5
    assert abs(float(box.height) * PT_TO_MM - 297.0) < 0.5
    # Verify non-trivial label drawing stream (offscreen QPA outlines glyphs as vector paths)
    assert len(reader.pages[0].get_contents().get_data()) > 1000

