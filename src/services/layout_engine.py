"""Pure-millimetre layout geometry, font metrics, wrapping, and diagnostics engine."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from src.constants import MM_TO_PT, PT_TO_MM
from src.models.project import GeneratedLabel
from src.models.template import LabelElement, LabelTemplate, PageSettings

_REGISTERED_RL_FONTS: dict[tuple[str, bool, bool], str] = {}

# Windows TTF candidates mapped to (regular, bold, italic, bold_italic)
_WINDOWS_TTF_MAP: dict[str, tuple[str, str, str, str]] = {
    "Helvetica": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
}

_TYPE1_FALLBACK: dict[str, tuple[str, str, str, str]] = {
    "Helvetica": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Arial": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Calibri": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Segoe UI": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Verdana": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Tahoma": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Times New Roman": ("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"),
    "Georgia": ("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"),
    "Courier New": ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"),
}


def resolve_reportlab_font(font_family: str, bold: bool = False, italic: bool = False) -> str:
    """Return a registered ReportLab font name matching family/bold/italic."""
    key = (font_family, bold, italic)
    if key in _REGISTERED_RL_FONTS:
        return _REGISTERED_RL_FONTS[key]

    variant_idx = (1 if bold else 0) + (2 if italic else 0)

    # Attempt Windows TTF registration for exact metric parity with Qt/Office
    if font_family in _WINDOWS_TTF_MAP:
        ttf_name = _WINDOWS_TTF_MAP[font_family][variant_idx]
        win_fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        ttf_path = win_fonts_dir / ttf_name
        if ttf_path.exists():
            rl_alias = f"TTF_{font_family.replace(' ', '_')}_{variant_idx}"
            try:
                if rl_alias not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(rl_alias, str(ttf_path)))
                _REGISTERED_RL_FONTS[key] = rl_alias
                return rl_alias
            except Exception:
                pass

    fallback_tuple = _TYPE1_FALLBACK.get(font_family, _TYPE1_FALLBACK["Helvetica"])
    rl_name = fallback_tuple[variant_idx]
    _REGISTERED_RL_FONTS[key] = rl_name
    return rl_name


@dataclass
class LabelSlotGeometry:
    """Physical placement of one label slot on a page in mm (top-down)."""

    slot_index: int
    row: int
    col: int
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float


@dataclass
class PageGeometry:
    """Full page layout dimensions and label slot grid in mm."""

    page_width_mm: float
    page_height_mm: float
    slots: list[LabelSlotGeometry] = field(default_factory=list)


@dataclass
class ElementLayoutMetrics:
    """Computed wrapped lines and overflow status for a single element."""

    element_id: str
    lines: list[str]
    effective_font_size_pt: float
    line_height_mm: float
    required_height_mm: float
    max_line_width_mm: float
    overflow_vertical: bool
    overflow_horizontal: bool

    @property
    def has_overflow(self) -> bool:
        return self.overflow_vertical or self.overflow_horizontal


@dataclass
class PositionedElement:
    """Element with resolved render coordinates (accounting for vertical flow if enabled)."""

    element: LabelElement
    x_mm: float
    y_mm: float
    metrics: ElementLayoutMetrics


@dataclass
class LabelLayoutDiagnostics:
    """Diagnostics for a generated label (overflowing elements & missing mapped fields)."""

    label_id: str
    overflow_elements: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    element_metrics: dict[str, ElementLayoutMetrics] = field(default_factory=dict)

    @property
    def has_issues(self) -> bool:
        return bool(self.overflow_elements or self.missing_fields)


def compute_label_slot_positions(ps: PageSettings) -> PageGeometry:
    """Compute exact mm positions for every label slot on a page."""
    page_w, page_h = ps.effective_page_size_mm()
    slots: list[LabelSlotGeometry] = []
    idx = 0
    for r in range(max(1, int(ps.rows))):
        for c in range(max(1, int(ps.columns))):
            x = ps.margin_left_mm + ps.offset_x_mm + c * (ps.label_width_mm + ps.horizontal_gap_mm)
            y = ps.margin_top_mm + ps.offset_y_mm + r * (ps.label_height_mm + ps.vertical_gap_mm)
            slots.append(
                LabelSlotGeometry(
                    slot_index=idx,
                    row=r,
                    col=c,
                    x_mm=x,
                    y_mm=y,
                    width_mm=ps.label_width_mm,
                    height_mm=ps.label_height_mm,
                )
            )
            idx += 1
    return PageGeometry(page_width_mm=page_w, page_height_mm=page_h, slots=slots)


def measure_text_width_mm(
    text: str,
    font_family: str,
    font_size_pt: float,
    bold: bool = False,
    italic: bool = False,
) -> float:
    """Measure string width in millimetres using ReportLab font metrics."""
    rl_font = resolve_reportlab_font(font_family, bold=bold, italic=italic)
    width_pt = pdfmetrics.stringWidth(text, rl_font, font_size_pt)
    return width_pt * PT_TO_MM


def get_font_ascent_mm(
    font_family: str,
    font_size_pt: float,
    bold: bool = False,
    italic: bool = False,
) -> float:
    """Return baseline ascent offset in millimetres."""
    rl_font = resolve_reportlab_font(font_family, bold=bold, italic=italic)
    try:
        face = pdfmetrics.getFont(rl_font).face
        ascent_1000 = getattr(face, "ascent", 750) or 750
        return (ascent_1000 / 1000.0) * font_size_pt * PT_TO_MM
    except Exception:
        return 0.78 * font_size_pt * PT_TO_MM


def wrap_text_to_lines(
    text: str,
    max_width_mm: float,
    font_family: str,
    font_size_pt: float,
    bold: bool = False,
    italic: bool = False,
    wrap_text: bool = True,
) -> list[str]:
    """Wrap text into lines fitting within max_width_mm without dropping characters."""
    if not text:
        return []
    paragraphs = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not wrap_text:
        return paragraphs

    rl_font = resolve_reportlab_font(font_family, bold=bold, italic=italic)
    max_width_pt = max(4.0, max_width_mm * MM_TO_PT)
    lines: list[str] = []

    for para in paragraphs:
        if not para.strip():
            lines.append("")
            continue
        words = para.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip() if current else word
            if pdfmetrics.stringWidth(candidate, rl_font, font_size_pt) <= max_width_pt:
                current = candidate
            else:
                if current:
                    lines.append(current)
                    current = ""
                # Break oversized single word only if wider than the entire box
                if pdfmetrics.stringWidth(word, rl_font, font_size_pt) <= max_width_pt:
                    current = word
                else:
                    chunk = ""
                    for ch in word:
                        if pdfmetrics.stringWidth(chunk + ch, rl_font, font_size_pt) <= max_width_pt or not chunk:
                            chunk += ch
                        else:
                            lines.append(chunk)
                            chunk = ch
                    current = chunk
        if current or not lines:
            lines.append(current)

    return lines


def compute_element_metrics(
    elem: LabelElement,
    auto_fit: bool = False,
    min_font_pt: float = 5.5,
) -> ElementLayoutMetrics:
    """Compute wrapped lines, height requirements, and overflow flags for an element."""
    text = elem.text_value if elem.text_value != "" else (elem.static_text if elem.source_type == "static" else "")
    font_pt = float(elem.font_size_pt)

    def _measure(pt: float) -> tuple[list[str], float, float, float]:
        lines = wrap_text_to_lines(
            text,
            max_width_mm=elem.width_mm,
            font_family=elem.font_family,
            font_size_pt=pt,
            bold=elem.bold,
            italic=elem.italic,
            wrap_text=elem.wrap_text,
        )
        line_h = pt * PT_TO_MM * elem.line_spacing
        req_h = len(lines) * line_h if lines else 0.0
        max_w = max(
            (measure_text_width_mm(ln, elem.font_family, pt, elem.bold, elem.italic) for ln in lines),
            default=0.0,
        )
        return lines, line_h, req_h, max_w

    lines, line_h, req_h, max_w = _measure(font_pt)

    if auto_fit and text.strip():
        while (req_h > elem.height_mm + 0.15 or max_w > elem.width_mm + 0.15) and font_pt > min_font_pt:
            font_pt = round(max(min_font_pt, font_pt - 0.5), 1)
            lines, line_h, req_h, max_w = _measure(font_pt)

    overflow_v = bool(text.strip()) and (req_h > elem.height_mm + 0.25)
    overflow_h = bool(text.strip()) and (max_w > elem.width_mm + 0.25)

    return ElementLayoutMetrics(
        element_id=elem.element_id,
        lines=lines,
        effective_font_size_pt=font_pt,
        line_height_mm=line_h,
        required_height_mm=req_h,
        max_line_width_mm=max_w,
        overflow_vertical=overflow_v,
        overflow_horizontal=overflow_h,
    )


def compute_label_render_positions(
    elements: list[LabelElement],
    template: LabelTemplate,
    auto_fit: bool = False,
) -> list[PositionedElement]:
    """Compute effective (x_mm, y_mm) positions for elements inside a label.

    When template.flow_vertically is True, non-empty elements stack cleanly from
    padding_top_mm without overlapping when earlier elements wrap across lines.
    """
    positioned: list[PositionedElement] = []
    if not template.flow_vertically:
        for elem in elements:
            m = compute_element_metrics(elem, auto_fit=auto_fit)
            positioned.append(PositionedElement(elem, elem.x_mm, elem.y_mm, m))
        return positioned

    cursor_y = float(template.padding_top_mm)
    gap = max(0.0, float(template.element_gap_mm))
    for elem in elements:
        m = compute_element_metrics(elem, auto_fit=auto_fit)
        if not m.lines or not any(ln.strip() for ln in m.lines):
            positioned.append(PositionedElement(elem, elem.x_mm, cursor_y, m))
            continue
        positioned.append(PositionedElement(elem, elem.x_mm, round(cursor_y, 3), m))
        cursor_y += m.required_height_mm + gap
    return positioned


def evaluate_label_diagnostics(
    label: GeneratedLabel,
    template: LabelTemplate,
    auto_fit: bool = False,
) -> LabelLayoutDiagnostics:
    """Evaluate a label for overflowing text, out-of-bounds elements, and missing fields."""
    overflow_elems: list[str] = []
    missing_fields: list[str] = []
    metrics_map: dict[str, ElementLayoutMetrics] = {}

    lbl_w = template.page_settings.label_width_mm
    lbl_h = template.page_settings.label_height_mm
    max_content_bottom = lbl_h - template.padding_bottom_mm + 0.2

    positioned = compute_label_render_positions(label.elements, template, auto_fit=auto_fit)

    for pe in positioned:
        elem = pe.element
        m = pe.metrics
        metrics_map[elem.element_id] = m

        if elem.source_type == "field" and not elem.text_value.strip():
            if elem.field_name and elem.field_name not in missing_fields:
                missing_fields.append(elem.field_name)

        if template.flow_vertically:
            bottom_y = pe.y_mm + m.required_height_mm
            overflow_v = bool(m.lines) and (bottom_y > max_content_bottom)
            out_of_bounds = (
                pe.x_mm < -0.1
                or (pe.x_mm + elem.width_mm) > lbl_w + 0.2
                or overflow_v
            )
            has_elem_overflow = m.overflow_horizontal or out_of_bounds
        else:
            out_of_bounds = (
                elem.x_mm < -0.1
                or elem.y_mm < -0.1
                or (elem.x_mm + elem.width_mm) > lbl_w + 0.2
                or (elem.y_mm + elem.height_mm) > lbl_h + 0.2
            )
            has_elem_overflow = m.has_overflow or out_of_bounds

        if has_elem_overflow:
            overflow_elems.append(elem.name or elem.field_name or elem.element_id)

    return LabelLayoutDiagnostics(
        label_id=label.label_id,
        overflow_elements=overflow_elems,
        missing_fields=missing_fields,
        element_metrics=metrics_map,
    )
