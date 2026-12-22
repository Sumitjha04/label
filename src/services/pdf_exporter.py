"""Exact-dimension PDF generation service using ReportLab."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from src.models.project import GeneratedLabel
from src.models.template import LabelTemplate, PageSettings
from src.services.layout_engine import (
    compute_label_render_positions,
    compute_label_slot_positions,
    get_font_ascent_mm,
    resolve_reportlab_font,
)


@dataclass
class PdfExportOptions:
    """Configuration for exporting labels to PDF without unintended scaling."""

    scope: str = "all"  # "all", "selected", "individual"
    selected_label_ids: set[str] | None = None
    individual_label_id: str | None = None
    start_slot_index: int = 0

    override_page_size_name: str | None = None
    override_orientation: str | None = None
    override_custom_width_mm: float | None = None
    override_custom_height_mm: float | None = None

    scale_percent: float = 100.0  # Never auto-scaled; strictly 100% unless user changes
    draw_cut_guides: bool = False
    auto_fit_overflow: bool = False
    document_title: str = "Address Labels"


def filter_labels_for_export(
    labels: list[GeneratedLabel],
    options: PdfExportOptions,
) -> list[GeneratedLabel]:
    """Filter and order labels according to export scope."""
    ordered = sorted(labels, key=lambda l: l.position_index)
    if options.scope == "individual":
        if not options.individual_label_id:
            return []
        return [l for l in ordered if l.label_id == options.individual_label_id]
    if options.scope == "selected":
        ids = options.selected_label_ids or set()
        return [l for l in ordered if l.label_id in ids and l.included]
    # "all"
    return [l for l in ordered if l.included]


def effective_export_page_settings(
    template: LabelTemplate,
    options: PdfExportOptions,
) -> PageSettings:
    """Return PageSettings with any user-selected paper/orientation overrides applied."""
    ps = copy.deepcopy(template.page_settings)
    if options.override_page_size_name:
        ps.page_size_name = options.override_page_size_name
        if ps.page_size_name == "Custom":
            if options.override_custom_width_mm:
                ps.custom_width_mm = float(options.override_custom_width_mm)
            if options.override_custom_height_mm:
                ps.custom_height_mm = float(options.override_custom_height_mm)
    if options.override_orientation:
        ps.orientation = options.override_orientation
    return ps


def _parse_rl_color(hex_color: str) -> colors.Color:
    try:
        return colors.HexColor(hex_color)
    except Exception:
        return colors.HexColor("#1E293B")


def export_labels_to_pdf(
    output_path: str | Path,
    template: LabelTemplate,
    labels: list[GeneratedLabel],
    options: PdfExportOptions | None = None,
) -> int:
    """Export labels to a print-ready PDF preserving exact physical mm dimensions.

    Returns the number of PDF pages written.
    """
    opts = options or PdfExportOptions()
    target_labels = filter_labels_for_export(labels, opts)
    if not target_labels:
        raise ValueError("No labels selected or included for PDF export.")

    ps = effective_export_page_settings(template, opts)
    geom = compute_label_slot_positions(ps)
    page_w_mm = geom.page_width_mm
    page_h_mm = geom.page_height_mm
    per_page = max(1, len(geom.slots))

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    c = canvas.Canvas(str(out_file), pagesize=(page_w_mm * mm, page_h_mm * mm))
    c.setTitle(opts.document_title or "Address Labels")
    c.setAuthor("OfficeLabel Pro")
    c.setCreator("OfficeLabel Pro")

    # Pad leading empty slots if user chose a non-zero start slot on the first sheet
    start_offset = max(0, min(per_page - 1, int(opts.start_slot_index)))
    padded: list[GeneratedLabel | None] = [None] * start_offset + list(target_labels)

    pages_written = 0
    scale_factor = float(opts.scale_percent) / 100.0
    apply_scale = abs(scale_factor - 1.0) > 1e-4

    for page_start in range(0, len(padded), per_page):
        page_slice = padded[page_start : page_start + per_page]
        c.saveState()

        if apply_scale:
            # Scale anchored at top-left so margins remain predictable
            c.translate(0, page_h_mm * mm)
            c.scale(scale_factor, scale_factor)
            c.translate(0, -page_h_mm * mm)

        for slot_idx, lbl in enumerate(page_slice):
            if slot_idx >= len(geom.slots):
                break
            slot = geom.slots[slot_idx]

            if opts.draw_cut_guides:
                c.saveState()
                c.setStrokeColor(colors.HexColor("#CBD5E1"))
                c.setLineWidth(0.4)
                c.setDash(2, 2)
                y_bottom_mm = page_h_mm - slot.y_mm - slot.height_mm
                c.rect(
                    slot.x_mm * mm,
                    y_bottom_mm * mm,
                    slot.width_mm * mm,
                    slot.height_mm * mm,
                    stroke=1,
                    fill=0,
                )
                c.restoreState()

            if lbl is None:
                continue

            positioned = compute_label_render_positions(
                lbl.elements, template, auto_fit=opts.auto_fit_overflow
            )
            for pe in positioned:
                elem = pe.element
                metrics = pe.metrics
                if not metrics.lines:
                    continue

                rl_font = resolve_reportlab_font(
                    elem.font_family, bold=elem.bold, italic=elem.italic
                )
                font_pt = metrics.effective_font_size_pt
                ascent_mm = get_font_ascent_mm(
                    elem.font_family, font_pt, bold=elem.bold, italic=elem.italic
                )

                c.saveState()
                c.setFont(rl_font, font_pt)
                c.setFillColor(_parse_rl_color(elem.color_hex))

                ex_mm = slot.x_mm + pe.x_mm
                ey_mm = slot.y_mm + pe.y_mm

                for line_idx, line_text in enumerate(metrics.lines):
                    baseline_top_mm = ey_mm + ascent_mm + line_idx * metrics.line_height_mm
                    y_rl_mm = page_h_mm - baseline_top_mm
                    if elem.alignment == "center":
                        c.drawCentredString((ex_mm + elem.width_mm / 2.0) * mm, y_rl_mm * mm, line_text)
                    elif elem.alignment == "right":
                        c.drawRightString((ex_mm + elem.width_mm) * mm, y_rl_mm * mm, line_text)
                    else:
                        c.drawString(ex_mm * mm, y_rl_mm * mm, line_text)

                c.restoreState()

        c.restoreState()
        c.showPage()
        pages_written += 1

    c.save()
    return pages_written
