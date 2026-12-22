"""Direct desktop printing service using Qt QPrinter with exact mm dimensions."""

from __future__ import annotations

import math

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPen
from PySide6.QtPrintSupport import QPrintDialog, QPrintPreviewDialog, QPrinter
from PySide6.QtWidgets import QWidget

from src.constants import PAGE_SIZES_MM
from src.models.project import GeneratedLabel
from src.models.template import LabelTemplate
from src.services.layout_engine import (
    compute_label_render_positions,
    compute_label_slot_positions,
)
from src.services.pdf_exporter import (
    PdfExportOptions,
    effective_export_page_settings,
    filter_labels_for_export,
)

_PAGE_SIZE_IDS: dict[str, QPageSize.PageSizeId] = {
    "A4": QPageSize.PageSizeId.A4,
    "Letter": QPageSize.PageSizeId.Letter,
    "Legal": QPageSize.PageSizeId.Legal,
    "A5": QPageSize.PageSizeId.A5,
    "B5": QPageSize.PageSizeId.B5,
}


def _build_qpage_size(page_size_name: str, custom_w_mm: float, custom_h_mm: float) -> QPageSize:
    if page_size_name in _PAGE_SIZE_IDS:
        return QPageSize(_PAGE_SIZE_IDS[page_size_name])
    if page_size_name in PAGE_SIZES_MM and page_size_name != "Custom":
        w, h = PAGE_SIZES_MM[page_size_name]
        return QPageSize(QSizeF(w, h), QPageSize.Unit.Millimeter)
    return QPageSize(QSizeF(custom_w_mm, custom_h_mm), QPageSize.Unit.Millimeter)


def configure_printer_for_template(
    printer: QPrinter,
    template: LabelTemplate,
    options: PdfExportOptions,
) -> tuple[float, float]:
    """Configure QPrinter paper size, orientation, and full-page zero margins."""
    ps = effective_export_page_settings(template, options)
    geom = compute_label_slot_positions(ps)
    page_w_mm, page_h_mm = geom.page_width_mm, geom.page_height_mm

    qsize = _build_qpage_size(ps.page_size_name, ps.custom_width_mm, ps.custom_height_mm)
    qorient = (
        QPageLayout.Orientation.Landscape
        if ps.orientation == "Landscape"
        else QPageLayout.Orientation.Portrait
    )
    printer.setPageSize(qsize)
    printer.setPageOrientation(qorient)
    printer.setFullPage(True)
    printer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    return page_w_mm, page_h_mm


def render_labels_to_printer(
    printer: QPrinter,
    template: LabelTemplate,
    labels: list[GeneratedLabel],
    options: PdfExportOptions,
) -> int:
    """Paint labels directly onto a configured QPrinter at exact physical mm coordinates."""
    target_labels = filter_labels_for_export(labels, options)
    if not target_labels:
        raise ValueError("No labels selected for printing.")

    ps = effective_export_page_settings(template, options)
    eff_tpl = template.clone(new_name=template.name, new_id_flag=False)
    eff_tpl.page_settings = ps

    geom = compute_label_slot_positions(ps)
    per_page = max(1, len(geom.slots))

    start_offset = max(0, min(per_page - 1, int(options.start_slot_index)))
    padded: list[GeneratedLabel | None] = [None] * start_offset + list(target_labels)
    total_pages = max(1, math.ceil(len(padded) / per_page))

    # Respect user page range if chosen in QPrintDialog
    from_page = 1
    to_page = total_pages
    if printer.printRange() == QPrinter.PrintRange.PageRange:
        if printer.fromPage() > 0:
            from_page = max(1, printer.fromPage())
        if printer.toPage() > 0:
            to_page = min(total_pages, printer.toPage())
        if from_page > to_page:
            from_page, to_page = 1, total_pages

    painter = QPainter()
    if not painter.begin(printer):
        printer_name = printer.printerName() or "selected printer"
        raise RuntimeError(
            f"Unable to start print job on '{printer_name}'. "
            "Check that the printer is online and ready, or export to PDF and print from your PDF viewer."
        )

    try:
        dev = painter.device()
        dpi_x = float(dev.logicalDpiX() or printer.logicalDpiX() or printer.resolution() or 300.0)
        dpi_y = float(dev.logicalDpiY() or printer.logicalDpiY() or printer.resolution() or 300.0)
        px_per_mm_x = dpi_x / 25.4
        px_per_mm_y = dpi_y / 25.4
        scale_factor = float(options.scale_percent) / 100.0

        # When fullPage(True) is set, (0, 0) in QPainter corresponds to top-left of physical paper
        # on PDF/full-page drivers; if driver reports non-zero pageRect offset while fullPage is False,
        # account for it cleanly.
        origin_offset_x_px = 0.0
        origin_offset_y_px = 0.0
        if not printer.fullPage():
            pr_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
            origin_offset_x_px = -pr_rect.x()
            origin_offset_y_px = -pr_rect.y()

        pages_printed = 0
        for page_num in range(from_page, to_page + 1):
            if pages_printed > 0:
                if not printer.newPage():
                    raise RuntimeError("Printer failed while advancing to the next page.")

            page_start = (page_num - 1) * per_page
            page_slice = padded[page_start : page_start + per_page]

            for slot_idx, lbl in enumerate(page_slice):
                if slot_idx >= len(geom.slots):
                    break
                slot = geom.slots[slot_idx]

                if options.draw_cut_guides:
                    pen = QPen(QColor("#CBD5E1"), max(1.0, 0.25 * px_per_mm_x), Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(
                        QRectF(
                            origin_offset_x_px + slot.x_mm * px_per_mm_x * scale_factor,
                            origin_offset_y_px + slot.y_mm * px_per_mm_y * scale_factor,
                            slot.width_mm * px_per_mm_x * scale_factor,
                            slot.height_mm * px_per_mm_y * scale_factor,
                        )
                    )

                if lbl is None:
                    continue

                positioned = compute_label_render_positions(
                    lbl.elements, eff_tpl, auto_fit=options.auto_fit_overflow
                )
                for pe in positioned:
                    elem = pe.element
                    metrics = pe.metrics
                    if not metrics.lines:
                        continue

                    qfont = QFont(elem.font_family)
                    qfont.setPointSizeF(metrics.effective_font_size_pt * scale_factor)
                    qfont.setBold(elem.bold)
                    qfont.setItalic(elem.italic)
                    painter.setFont(qfont)
                    painter.setPen(QColor(elem.color_hex or "#111827"))

                    fm = painter.fontMetrics()
                    ascent_px = fm.ascent()
                    ex_px = origin_offset_x_px + (slot.x_mm + pe.x_mm) * px_per_mm_x * scale_factor
                    ey_px = origin_offset_y_px + (slot.y_mm + pe.y_mm) * px_per_mm_y * scale_factor
                    ew_px = elem.width_mm * px_per_mm_x * scale_factor
                    line_h_px = metrics.line_height_mm * px_per_mm_y * scale_factor

                    for line_idx, line_text in enumerate(metrics.lines):
                        y_base = ey_px + ascent_px + line_idx * line_h_px
                        text_w = fm.horizontalAdvance(line_text)
                        if elem.alignment == "center":
                            x_pos = ex_px + (ew_px - text_w) / 2.0
                        elif elem.alignment == "right":
                            x_pos = ex_px + (ew_px - text_w)
                        else:
                            x_pos = ex_px
                        painter.drawText(QPointF(x_pos, y_base), line_text)

            pages_printed += 1

        return pages_printed
    finally:
        painter.end()


def print_labels_with_dialog(
    parent: QWidget,
    template: LabelTemplate,
    labels: list[GeneratedLabel],
    options: PdfExportOptions,
) -> int | None:
    """Open native Windows print dialog and print labels if accepted."""
    target_labels = filter_labels_for_export(labels, options)
    if not target_labels:
        raise ValueError("No labels selected or included for printing.")

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    configure_printer_for_template(printer, template, options)
    printer.setDocName(options.document_title or "OfficeLabel Pro Labels")

    dialog = QPrintDialog(printer, parent)
    dialog.setWindowTitle("Print Labels")
    ps = effective_export_page_settings(template, options)
    per_page = max(1, ps.labels_per_page())
    total_pages = max(1, math.ceil((max(0, options.start_slot_index) + len(target_labels)) / per_page))
    dialog.setMinMax(1, total_pages)
    dialog.setFromTo(1, total_pages)

    if dialog.exec() != QPrintDialog.DialogCode.Accepted:
        return None

    # Preserve the user's DEVMODE/driver choices (printer, PIN, tray, copies, range)
    printer.setFullPage(True)
    return render_labels_to_printer(printer, template, labels, options)


def open_native_print_preview(
    parent: QWidget,
    template: LabelTemplate,
    labels: list[GeneratedLabel],
    options: PdfExportOptions,
) -> None:
    """Open Qt native Print Preview dialog (with direct Print button)."""
    target_labels = filter_labels_for_export(labels, options)
    if not target_labels:
        raise ValueError("No labels selected or included for printing.")

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    configure_printer_for_template(printer, template, options)
    printer.setDocName(options.document_title or "OfficeLabel Pro Labels")

    preview = QPrintPreviewDialog(printer, parent)
    preview.setWindowTitle("Print Preview - OfficeLabel Pro")
    preview.paintRequested.connect(
        lambda pr: render_labels_to_printer(pr, template, labels, options)
    )
    preview.exec()
