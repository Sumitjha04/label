"""Tests for layout engine geometry, wrapping, diagnostics, and label editing modes."""

from __future__ import annotations

from src.models.project import ContactRecord, Project
from src.models.template import LabelTemplate, PageSettings, build_default_elements
from src.services.label_generator import (
    auto_fit_label_elements,
    generate_labels_for_project,
    reset_label_to_template,
    sync_template_to_labels,
)
from src.services.layout_engine import (
    compute_label_slot_positions,
    evaluate_label_diagnostics,
)


def test_slot_geometry_exact_mm() -> None:
    ps = PageSettings(
        page_size_name="A4",
        orientation="Portrait",
        margin_top_mm=15.1,
        margin_bottom_mm=15.1,
        margin_left_mm=4.65,
        margin_right_mm=4.65,
        columns=2,
        rows=7,
        label_width_mm=99.1,
        label_height_mm=38.1,
        horizontal_gap_mm=2.5,
        vertical_gap_mm=0.0,
    )
    assert ps.validate() == []
    geom = compute_label_slot_positions(ps)
    assert geom.page_width_mm == 210.0
    assert geom.page_height_mm == 297.0
    assert len(geom.slots) == 14
    assert geom.slots[0].x_mm == 4.65
    assert geom.slots[0].y_mm == 15.1
    # Second column starts at 4.65 + 99.1 + 2.5 = 106.25 mm
    assert abs(geom.slots[1].x_mm - 106.25) < 1e-6


def test_overflow_detection_autofit_and_individual_vs_global_modes() -> None:
    ps = PageSettings()
    tpl = LabelTemplate(
        page_settings=ps,
        elements=build_default_elements(ps.label_width_mm, ps.label_height_mm),
    )
    contacts = [
        ContactRecord(
            mapped_data={
                "Full Name": "Dr. Eleanor Vance-Montgomery",
                "Designation": "Senior Vice President of Global Supply Chain Operations and Strategic Procurement",
                "Organization": "Northstar Precision Manufacturing Corporation International",
                "Address": "1450 Industrial Parkway, Building 4, Suite 300B, North Wing, Dock 9, Illinois Distribution Hub",
                "City": "Chicago",
                "Postal Code": "06061",
            }
        ),
        ContactRecord(
            mapped_data={
                "Full Name": "Marcus Sterling",
                "Designation": "",
                "Organization": "",
                "Address": "88 Pinehaven Lane",
                "City": "Portland",
                "Postal Code": "97205",
            }
        ),
    ]
    project = Project(name="Test Mode Project", template=tpl, contacts=contacts)
    labels = generate_labels_for_project(project, auto_fit_long_text=False)
    assert len(labels) == 2

    # Label 0 has overflowing long designation/address before auto-fit
    diag0 = evaluate_label_diagnostics(labels[0], tpl)
    assert len(diag0.overflow_elements) >= 1

    # Label 1 has missing Designation and Organization
    diag1 = evaluate_label_diagnostics(labels[1], tpl)
    assert "Designation" in diag1.missing_fields
    assert "Organization" in diag1.missing_fields

    # Auto-fit adjusts font size so overflow resolves without cutting off text
    adjusted = auto_fit_label_elements(labels[0], min_font_pt=5.0)
    assert adjusted >= 1
    diag0_after = evaluate_label_diagnostics(labels[0], tpl)
    assert len(diag0_after.overflow_elements) == 0

    # Individual edit on label 1 does not affect label 0 or global template
    labels[1].has_custom_override = True
    labels[1].elements[0].text_value = "Custom Recipient Override"
    assert labels[0].elements[0].text_value == "Dr. Eleanor Vance-Montgomery"
    assert project.template.elements[0].font_family == "Helvetica"

    # Global edit changes template font family and propagates to non-custom labels
    project.template.elements[0].font_family = "Arial"
    sync_template_to_labels(project, preserve_custom_overrides=True)
    assert labels[0].elements[0].font_family == "Arial"
    assert labels[1].elements[0].text_value == "Custom Recipient Override"

    # Reset label 1 reverts it back to template
    reset_label_to_template(labels[1], project.template, contacts[1])
    assert labels[1].has_custom_override is False
    assert labels[1].elements[0].text_value == "Marcus Sterling"
    assert labels[1].elements[0].font_family == "Arial"
