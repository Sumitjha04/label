"""Tests for the 2x6 Executive/Diplomatic flowing label template and Unicode PDF export."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from src.constants import PT_TO_MM
from src.models.project import ContactRecord, Project
from src.models.template import get_builtin_templates
from src.services.label_generator import generate_labels_for_project
from src.services.layout_engine import (
    compute_label_render_positions,
    compute_label_slot_positions,
    evaluate_label_diagnostics,
)
from src.services.pdf_exporter import PdfExportOptions, export_labels_to_pdf


def test_executive_2x6_flowing_layout_and_unicode_pdf(tmp_path: Path) -> None:
    templates = {t.template_id: t for t in get_builtin_templates()}
    tpl = templates["builtin_a4_2x6_exec"]
    assert tpl.flow_vertically is True
    assert tpl.page_settings.columns == 2
    assert tpl.page_settings.rows == 6
    assert tpl.page_settings.labels_per_page() == 12
    assert tpl.page_settings.label_width_mm == 100.01
    assert tpl.page_settings.label_height_mm == 44.45
    assert tpl.page_settings.margin_top_mm == 7.65
    assert tpl.page_settings.margin_left_mm == 4.825
    assert tpl.page_settings.horizontal_gap_mm == 2.0
    assert tpl.page_settings.vertical_gap_mm == 3.0
    assert tpl.validate() == []

    geom = compute_label_slot_positions(tpl.page_settings)
    assert abs(geom.slots[0].x_mm - 4.825) < 1e-6
    assert abs(geom.slots[0].y_mm - 7.65) < 1e-6
    assert abs(geom.slots[1].x_mm - (4.825 + 100.01 + 2.0)) < 1e-6
    assert abs(geom.slots[2].y_mm - (7.65 + 44.45 + 3.0)) < 1e-6

    contacts = [
        ContactRecord(
            mapped_data={
                "Title": "H.E.",
                "Full Name": "Abdenor Khelifi",
                "Designation": "Ambassador",
                "Organization": "Embassy of Algeria in New Delhi",
                "Address": "B-6, Anand Niketan, New Delhi - 110021",
            }
        ),
        ContactRecord(
            mapped_data={
                "Title": "H.E.",
                "Full Name": "Abdulla Saif Al Nuaimi",
                "Designation": "Ambassador",
                "Organization": "Embassy of the United Arab Emirates in New Delhi",
                "Address": "12, Chandragupta Marg Chanakyapuri New Delhi-110021.",
            }
        ),
        ContactRecord(
            mapped_data={
                "Title": "",
                "Full Name": "Dikshu Chandra Kukreja",
                "Designation": "Honorary Consul General",
                "Organization": "Honorary Consulate of the Republic of Albania in New Delhi",
                "Address": "D-1, third floor, Aashirwad Building, Green Park, New Delhi-110016",
            }
        ),
        ContactRecord(
            mapped_data={
                "Title": "H.E.",
                "Full Name": "Diana Mickevičienė",
                "Designation": "Ambassador",
                "Organization": "Embassy of the Republic of Lithuania in India",
                "Address": "E-4/3 Vasant Vihar, New Delhi 110057",
            }
        ),
        ContactRecord(
            mapped_data={
                "Title": "H.E.",
                "Full Name": "Eliška Žigová",
                "Designation": "Ambassador",
                "Organization": "Embassy of the Czech Republic",
                "Address": "50-M, Niti Marg, Chanakyapuri, New Delhi- 110021",
            }
        ),
        ContactRecord(
            mapped_data={
                "Title": "H.E.",
                "Full Name": "Piotr Antoni Świtalski",
                "Designation": "Ambassador",
                "Organization": "Embassy of the Republic of Poland",
                "Address": "50-M, Shantipath, Chanakyapuri, New Delhi 110021",
            }
        ),
    ]

    proj = Project(name="Diplomatic Corps Labels", template=tpl, contacts=contacts)
    labels = generate_labels_for_project(proj)
    assert len(labels) == 6

    # Check pattern formatting (no leading space when Title is blank)
    assert labels[0].elements[0].text_value == "H.E. Abdenor Khelifi"
    assert labels[2].elements[0].text_value == "Dikshu Chandra Kukreja"
    assert labels[1].elements[1].text_value == "Ambassador, Embassy of the United Arab Emirates in New Delhi"

    # Check dynamic flow pushes address down when designation wraps to 2 lines
    pos_short = compute_label_render_positions(labels[0].elements, tpl)
    pos_long = compute_label_render_positions(labels[2].elements, tpl)
    assert len(pos_short[1].metrics.lines) == 1
    assert len(pos_long[1].metrics.lines) == 2
    assert pos_long[2].y_mm > pos_short[2].y_mm

    # Diagnostics pass with zero overflow
    for lbl in labels:
        diag = evaluate_label_diagnostics(lbl, tpl)
        assert diag.overflow_elements == []

    # Export PDF and verify A4 size and Unicode preservation
    out_pdf = tmp_path / "diplomatic_2x6.pdf"
    pages = export_labels_to_pdf(out_pdf, tpl, labels, PdfExportOptions(scope="all"))
    assert pages == 1

    reader = PdfReader(str(out_pdf))
    box = reader.pages[0].mediabox
    assert abs(float(box.width) * PT_TO_MM - 210.0) < 0.05
    assert abs(float(box.height) * PT_TO_MM - 297.0) < 0.05

    extracted = reader.pages[0].extract_text()
    assert "Abdenor Khelifi" in extracted
    assert "Mickevičienė" in extracted
    assert "Žigová" in extracted
    assert "Świtalski" in extracted
