"""Core business logic services for OfficeLabel Pro."""

from src.services.excel_importer import (
    ImportResult,
    apply_mappings_to_contacts,
    detect_duplicates,
    list_worksheets,
    load_spreadsheet,
    suggest_column_mappings,
)
from src.services.label_generator import (
    generate_labels_for_project,
    recompute_label_positions,
    sync_template_to_labels,
)
from src.services.layout_engine import (
    ElementLayoutMetrics,
    LabelLayoutDiagnostics,
    PageGeometry,
    compute_label_slot_positions,
    evaluate_label_diagnostics,
    wrap_text_to_lines,
)
from src.services.pdf_exporter import PdfExportOptions, export_labels_to_pdf

__all__ = [
    "ElementLayoutMetrics",
    "ImportResult",
    "LabelLayoutDiagnostics",
    "PageGeometry",
    "PdfExportOptions",
    "apply_mappings_to_contacts",
    "compute_label_slot_positions",
    "detect_duplicates",
    "evaluate_label_diagnostics",
    "export_labels_to_pdf",
    "generate_labels_for_project",
    "list_worksheets",
    "load_spreadsheet",
    "recompute_label_positions",
    "suggest_column_mappings",
    "sync_template_to_labels",
    "wrap_text_to_lines",
]
