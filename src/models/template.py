"""Label template, page geometry, and label element models (all dimensions in mm)."""

from __future__ import annotations

import copy
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from src.constants import ALIGNMENTS, ORIENTATIONS, PAGE_SIZES_MM


def new_id(prefix: str = "id") -> str:
    """Return a short unique identifier with the given prefix."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class PageSettings:
    """Physical page layout and label grid specifications in millimetres."""

    page_size_name: str = "A4"
    orientation: str = "Portrait"
    custom_width_mm: float = 210.0
    custom_height_mm: float = 297.0

    margin_top_mm: float = 15.1
    margin_bottom_mm: float = 15.1
    margin_left_mm: float = 4.65
    margin_right_mm: float = 4.65

    columns: int = 2
    rows: int = 7
    label_width_mm: float = 99.1
    label_height_mm: float = 38.1
    horizontal_gap_mm: float = 2.5
    vertical_gap_mm: float = 0.0

    # Fine-tuning positional offsets (for printer/sheet calibration)
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0

    def effective_page_size_mm(self) -> tuple[float, float]:
        """Return (width_mm, height_mm) accounting for page size and orientation."""
        if self.page_size_name == "Custom" or self.page_size_name not in PAGE_SIZES_MM:
            w, h = float(self.custom_width_mm), float(self.custom_height_mm)
        else:
            w, h = PAGE_SIZES_MM[self.page_size_name]
        if self.orientation == "Landscape":
            return (max(w, h), min(w, h)) if w < h else (h, w)
        return (w, h)

    def labels_per_page(self) -> int:
        """Return total label slots per sheet."""
        return max(1, int(self.columns)) * max(1, int(self.rows))

    def validate(self) -> list[str]:
        """Validate physical measurements and return a list of error/warning strings."""
        errors: list[str] = []
        page_w, page_h = self.effective_page_size_mm()
        if page_w <= 10 or page_h <= 10:
            errors.append("Page width and height must each be greater than 10 mm.")
        if self.orientation not in ORIENTATIONS:
            errors.append(f"Unsupported orientation: {self.orientation}")
        if self.columns < 1 or self.rows < 1:
            errors.append("Columns and rows must each be at least 1.")
        if self.label_width_mm <= 1 or self.label_height_mm <= 1:
            errors.append("Label width and height must each be greater than 1 mm.")
        if self.margin_top_mm < 0 or self.margin_bottom_mm < 0 or self.margin_left_mm < 0 or self.margin_right_mm < 0:
            errors.append("Page margins cannot be negative.")
        if self.horizontal_gap_mm < 0 or self.vertical_gap_mm < 0:
            errors.append("Horizontal and vertical label gaps cannot be negative.")

        total_w = (
            self.margin_left_mm
            + self.columns * self.label_width_mm
            + max(0, self.columns - 1) * self.horizontal_gap_mm
            + self.margin_right_mm
        )
        total_h = (
            self.margin_top_mm
            + self.rows * self.label_height_mm
            + max(0, self.rows - 1) * self.vertical_gap_mm
            + self.margin_bottom_mm
        )
        if total_w > page_w + 0.5:
            errors.append(
                f"Horizontal layout ({total_w:.2f} mm) exceeds page width ({page_w:.2f} mm)."
            )
        if total_h > page_h + 0.5:
            errors.append(
                f"Vertical layout ({total_h:.2f} mm) exceeds page height ({page_h:.2f} mm)."
            )
        return errors

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PageSettings:
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


@dataclass
class LabelElement:
    """A single text element inside a label, positioned in millimetres."""

    element_id: str = field(default_factory=lambda: new_id("el"))
    name: str = "Text Field"
    source_type: str = "field"  # "field", "static", or "pattern"
    field_name: str = "Full Name"
    static_text: str = ""
    pattern_text: str = ""  # e.g. "{Title} {Full Name}" or "{Designation}, {Organization}"
    text_value: str = ""  # Populated or manually edited text for an individual label

    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 89.0
    height_mm: float = 6.0

    font_family: str = "Arial"
    font_size_pt: float = 10.0
    bold: bool = False
    italic: bool = False
    alignment: str = "left"  # "left", "center", "right"
    line_spacing: float = 1.15
    wrap_text: bool = True
    color_hex: str = "#111827"
    is_custom_override: bool = False

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.source_type not in ("field", "static", "pattern"):
            errors.append(f"Invalid source_type '{self.source_type}' on element '{self.name}'.")
        if self.width_mm <= 0.5 or self.height_mm <= 0.5:
            errors.append(f"Element '{self.name}' width and height must be greater than 0.5 mm.")
        if self.font_size_pt < 4.0 or self.font_size_pt > 72.0:
            errors.append(f"Element '{self.name}' font size must be between 4 pt and 72 pt.")
        if self.alignment not in ALIGNMENTS:
            errors.append(f"Element '{self.name}' has invalid alignment '{self.alignment}'.")
        if self.line_spacing < 0.8 or self.line_spacing > 3.0:
            errors.append(f"Element '{self.name}' line spacing must be between 0.8 and 3.0.")
        return errors

    def clone(self) -> LabelElement:
        return copy.deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabelElement:
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


@dataclass
class LabelTemplate:
    """Reusable label sheet and element layout template."""

    template_id: str = field(default_factory=lambda: new_id("tpl"))
    name: str = "Standard A4 Address Label (2x7)"
    description: str = "A4 14-up address label sheet (99.1 x 38.1 mm)"
    page_settings: PageSettings = field(default_factory=PageSettings)

    # Internal margins inside each label (mm)
    padding_top_mm: float = 2.5
    padding_bottom_mm: float = 2.5
    padding_left_mm: float = 3.5
    padding_right_mm: float = 3.5

    # When True, elements stack vertically from padding_top_mm based on actual wrapped line heights
    flow_vertically: bool = False
    element_gap_mm: float = 0.75

    elements: list[LabelElement] = field(default_factory=list)
    is_builtin: bool = False
    created_at: str = ""
    updated_at: str = ""

    def validate(self) -> list[str]:
        errors = self.page_settings.validate()
        if not self.name.strip():
            errors.append("Template name cannot be empty.")
        if self.padding_left_mm + self.padding_right_mm >= self.page_settings.label_width_mm:
            errors.append("Horizontal label padding exceeds label width.")
        if self.padding_top_mm + self.padding_bottom_mm >= self.page_settings.label_height_mm:
            errors.append("Vertical label padding exceeds label height.")
        for elem in self.elements:
            errors.extend(elem.validate())
        return errors

    def content_bounds_mm(self) -> tuple[float, float, float, float]:
        """Return (left, top, width, height) of usable inner area within a single label."""
        w = max(1.0, self.page_settings.label_width_mm - self.padding_left_mm - self.padding_right_mm)
        h = max(1.0, self.page_settings.label_height_mm - self.padding_top_mm - self.padding_bottom_mm)
        return (self.padding_left_mm, self.padding_top_mm, w, h)

    def clone(self, new_name: str | None = None, new_id_flag: bool = True) -> LabelTemplate:
        cloned = copy.deepcopy(self)
        if new_id_flag:
            cloned.template_id = new_id("tpl")
        if new_name:
            cloned.name = new_name
        cloned.is_builtin = False
        return cloned

    def to_dict(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "name": self.name,
            "description": self.description,
            "page_settings": self.page_settings.to_dict(),
            "padding_top_mm": self.padding_top_mm,
            "padding_bottom_mm": self.padding_bottom_mm,
            "padding_left_mm": self.padding_left_mm,
            "padding_right_mm": self.padding_right_mm,
            "flow_vertically": self.flow_vertically,
            "element_gap_mm": self.element_gap_mm,
            "elements": [el.to_dict() for el in self.elements],
            "is_builtin": self.is_builtin,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabelTemplate:
        ps = PageSettings.from_dict(data.get("page_settings", {}))
        elements = [LabelElement.from_dict(e) for e in data.get("elements", [])]
        return cls(
            template_id=data.get("template_id") or new_id("tpl"),
            name=data.get("name", "Untitled Template"),
            description=data.get("description", ""),
            page_settings=ps,
            padding_top_mm=float(data.get("padding_top_mm", 2.5)),
            padding_bottom_mm=float(data.get("padding_bottom_mm", 2.5)),
            padding_left_mm=float(data.get("padding_left_mm", 3.5)),
            padding_right_mm=float(data.get("padding_right_mm", 3.5)),
            flow_vertically=bool(data.get("flow_vertically", False)),
            element_gap_mm=float(data.get("element_gap_mm", 0.75)),
            elements=elements,
            is_builtin=bool(data.get("is_builtin", False)),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )


def build_default_elements(label_width_mm: float, label_height_mm: float, pad_left: float = 3.5, pad_right: float = 3.5, pad_top: float = 2.5) -> list[LabelElement]:
    """Build clean default address-label elements scaled sensibly to the label dimensions."""
    usable_w = max(15.0, label_width_mm - pad_left - pad_right)
    usable_h = max(12.0, label_height_mm - pad_top * 2)
    scale = min(1.0, usable_h / 33.0)
    font_base = max(7.0, round(9.0 * scale, 1))
    name_font = max(8.0, round(10.5 * scale, 1))
    y = pad_top
    step = max(3.6, round(4.6 * scale, 2))
    addr_h = max(7.0, round(10.5 * scale, 2))

    elements = [
        LabelElement(
            element_id="el_name",
            name="Full Name",
            source_type="field",
            field_name="Full Name",
            x_mm=pad_left,
            y_mm=round(y, 2),
            width_mm=round(usable_w, 2),
            height_mm=round(step + 0.5, 2),
            font_family="Helvetica",
            font_size_pt=name_font,
            bold=True,
            line_spacing=1.15,
            wrap_text=True,
        ),
        LabelElement(
            element_id="el_desig",
            name="Designation",
            source_type="field",
            field_name="Designation",
            x_mm=pad_left,
            y_mm=round(y + step + 0.4, 2),
            width_mm=round(usable_w, 2),
            height_mm=round(step, 2),
            font_family="Helvetica",
            font_size_pt=font_base,
            italic=False,
            line_spacing=1.15,
            wrap_text=True,
        ),
        LabelElement(
            element_id="el_org",
            name="Organization",
            source_type="field",
            field_name="Organization",
            x_mm=pad_left,
            y_mm=round(y + step * 2 + 0.6, 2),
            width_mm=round(usable_w, 2),
            height_mm=round(step, 2),
            font_family="Helvetica",
            font_size_pt=font_base,
            bold=False,
            line_spacing=1.15,
            wrap_text=True,
        ),
        LabelElement(
            element_id="el_addr",
            name="Address",
            source_type="field",
            field_name="Address",
            x_mm=pad_left,
            y_mm=round(y + step * 3 + 0.8, 2),
            width_mm=round(usable_w, 2),
            height_mm=round(addr_h, 2),
            font_family="Helvetica",
            font_size_pt=font_base,
            line_spacing=1.15,
            wrap_text=True,
        ),
        LabelElement(
            element_id="el_city_zip",
            name="City",
            source_type="field",
            field_name="City",
            x_mm=pad_left,
            y_mm=round(y + step * 3 + addr_h + 1.0, 2),
            width_mm=round(usable_w * 0.58, 2),
            height_mm=round(step, 2),
            font_family="Helvetica",
            font_size_pt=font_base,
            line_spacing=1.15,
            wrap_text=True,
        ),
        LabelElement(
            element_id="el_postal",
            name="Postal Code",
            source_type="field",
            field_name="Postal Code",
            x_mm=round(pad_left + usable_w * 0.60, 2),
            y_mm=round(y + step * 3 + addr_h + 1.0, 2),
            width_mm=round(usable_w * 0.40, 2),
            height_mm=round(step, 2),
            font_family="Helvetica",
            font_size_pt=font_base,
            alignment="right",
            line_spacing=1.15,
            wrap_text=True,
        ),
    ]
    return elements


def build_executive_2x6_elements(
    label_width_mm: float = 100.01,
    pad_left: float = 2.0,
    pad_right: float = 2.0,
    pad_top: float = 2.0,
) -> list[LabelElement]:
    """Build 3 flowing address elements matching a 2x6 executive/diplomatic label layout."""
    usable_w = max(20.0, label_width_mm - pad_left - pad_right)
    return [
        LabelElement(
            element_id="el_exec_name",
            name="Title & Full Name",
            source_type="pattern",
            field_name="Full Name",
            pattern_text="{Title} {Full Name}",
            x_mm=pad_left,
            y_mm=pad_top,
            width_mm=round(usable_w, 2),
            height_mm=6.0,
            font_family="Arial",
            font_size_pt=10.5,
            bold=True,
            line_spacing=1.15,
            wrap_text=True,
            color_hex="#111827",
        ),
        LabelElement(
            element_id="el_exec_role",
            name="Designation & Organization",
            source_type="pattern",
            field_name="Designation",
            pattern_text="{Designation}, {Organization}",
            x_mm=pad_left,
            y_mm=round(pad_top + 5.5, 2),
            width_mm=round(usable_w, 2),
            height_mm=9.5,
            font_family="Arial",
            font_size_pt=9.0,
            bold=False,
            line_spacing=1.15,
            wrap_text=True,
            color_hex="#111827",
        ),
        LabelElement(
            element_id="el_exec_addr",
            name="Full Address",
            source_type="pattern",
            field_name="Address",
            pattern_text="{Address}, {City}, {State} - {Postal Code}, {Country}",
            x_mm=pad_left,
            y_mm=round(pad_top + 15.0, 2),
            width_mm=round(usable_w, 2),
            height_mm=14.0,
            font_family="Arial",
            font_size_pt=9.0,
            bold=False,
            line_spacing=1.15,
            wrap_text=True,
            color_hex="#111827",
        ),
    ]


def get_builtin_templates() -> list[LabelTemplate]:
    """Return standard commercial label sheet templates in exact physical mm."""
    specs = [
        (
            "builtin_a4_2x6_exec",
            "A4 Executive / Diplomatic Labels 2x6 (100.01 x 44.45 mm)",
            "12-up A4 two-column flowing address sheet (2x6, 100.01 x 44.45 mm, 7.65 mm top, 4.825 mm left, 2 mm H-gap, 3 mm V-gap).",
            PageSettings(
                page_size_name="A4",
                orientation="Portrait",
                margin_top_mm=7.65,
                margin_bottom_mm=7.65,
                margin_left_mm=4.825,
                margin_right_mm=3.155,
                columns=2,
                rows=6,
                label_width_mm=100.01,
                label_height_mm=44.45,
                horizontal_gap_mm=2.0,
                vertical_gap_mm=3.0,
            ),
        ),
        (
            "builtin_a4_2x7",
            "A4 Address Labels 2x7 (99.1 x 38.1 mm)",
            "Standard 14-up A4 mailing/address sheet (compatible with Avery L7163).",
            PageSettings(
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
            ),
        ),
        (
            "builtin_a4_3x8",
            "A4 Mailing Labels 3x8 (63.5 x 33.9 mm)",
            "Compact 24-up A4 address label sheet (compatible with Avery L7159).",
            PageSettings(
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
            ),
        ),
        (
            "builtin_a4_3x7",
            "A4 Address Labels 3x7 (63.5 x 38.1 mm)",
            "21-up A4 address label sheet (compatible with Avery L7160).",
            PageSettings(
                page_size_name="A4",
                orientation="Portrait",
                margin_top_mm=15.1,
                margin_bottom_mm=15.1,
                margin_left_mm=7.2,
                margin_right_mm=7.2,
                columns=3,
                rows=7,
                label_width_mm=63.5,
                label_height_mm=38.1,
                horizontal_gap_mm=2.5,
                vertical_gap_mm=0.0,
            ),
        ),
        (
            "builtin_a4_2x4",
            "A4 Shipping Labels 2x4 (99.1 x 67.7 mm)",
            "Large 8-up A4 parcel & dispatch label sheet (compatible with Avery L7165).",
            PageSettings(
                page_size_name="A4",
                orientation="Portrait",
                margin_top_mm=13.1,
                margin_bottom_mm=13.1,
                margin_left_mm=4.65,
                margin_right_mm=4.65,
                columns=2,
                rows=4,
                label_width_mm=99.1,
                label_height_mm=67.7,
                horizontal_gap_mm=2.5,
                vertical_gap_mm=0.0,
            ),
        ),
        (
            "builtin_letter_3x10",
            "US Letter Address Labels 3x10 (66.7 x 25.4 mm)",
            "30-up US Letter address sheet (compatible with Avery 5160).",
            PageSettings(
                page_size_name="Letter",
                orientation="Portrait",
                margin_top_mm=12.7,
                margin_bottom_mm=12.7,
                margin_left_mm=4.8,
                margin_right_mm=4.8,
                columns=3,
                rows=10,
                label_width_mm=66.7,
                label_height_mm=25.4,
                horizontal_gap_mm=3.1,
                vertical_gap_mm=0.0,
            ),
        ),
    ]
    result: list[LabelTemplate] = []
    for tid, name, desc, ps in specs:
        if tid == "builtin_a4_2x6_exec":
            elements = build_executive_2x6_elements(ps.label_width_mm)
            result.append(
                LabelTemplate(
                    template_id=tid,
                    name=name,
                    description=desc,
                    page_settings=ps,
                    padding_top_mm=2.0,
                    padding_bottom_mm=2.0,
                    padding_left_mm=2.0,
                    padding_right_mm=2.0,
                    flow_vertically=True,
                    element_gap_mm=0.65,
                    elements=elements,
                    is_builtin=True,
                )
            )
        else:
            elements = build_default_elements(ps.label_width_mm, ps.label_height_mm)
            result.append(
                LabelTemplate(
                    template_id=tid,
                    name=name,
                    description=desc,
                    page_settings=ps,
                    elements=elements,
                    is_builtin=True,
                )
            )
    return result
