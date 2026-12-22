"""Interactive QGraphicsView canvases for Label Design Editing and Live Page Preview."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QInputDialog,
)

from src.constants import PT_TO_MM
from src.models.project import GeneratedLabel
from src.models.template import LabelElement, LabelTemplate
from src.services.layout_engine import (
    compute_element_metrics,
    compute_label_render_positions,
    compute_label_slot_positions,
    evaluate_label_diagnostics,
    get_font_ascent_mm,
)

PX_PER_MM = 5.0  # 5 scene units per physical millimetre


def _scene_font(painter: QPainter, elem: LabelElement, font_pt: float) -> QFont:
    """Create a QFont sized in scene units so physical pt-to-mm ratio is exact on any DPI."""
    device_dpi = painter.device().logicalDpiY() or 96.0
    target_scene_px = font_pt * PT_TO_MM * PX_PER_MM
    adjusted_pt = max(1.0, target_scene_px * (72.0 / device_dpi))
    font = QFont(elem.font_family)
    font.setPointSizeF(adjusted_pt)
    font.setBold(elem.bold)
    font.setItalic(elem.italic)
    return font


def paint_label_element(
    painter: QPainter,
    elem: LabelElement,
    origin_x_mm: float,
    origin_y_mm: float,
    auto_fit: bool = False,
    highlight_overflow: bool = False,
    highlight_missing: bool = False,
) -> None:
    """Render a single LabelElement onto a QPainter using shared layout_engine metrics."""
    metrics = compute_element_metrics(elem, auto_fit=auto_fit)
    ex = (origin_x_mm + elem.x_mm) * PX_PER_MM
    ey = (origin_y_mm + elem.y_mm) * PX_PER_MM
    ew = elem.width_mm * PX_PER_MM
    eh = elem.height_mm * PX_PER_MM

    if highlight_overflow and metrics.has_overflow:
        painter.save()
        painter.setPen(QPen(QColor("#DC2626"), 1.0, Qt.PenStyle.SolidLine))
        painter.setBrush(QBrush(QColor(239, 68, 68, 22)))
        painter.drawRect(QRectF(ex, ey, ew, eh))
        painter.restore()
    elif highlight_missing and elem.source_type == "field" and not elem.text_value.strip():
        painter.save()
        painter.setPen(QPen(QColor("#D97706"), 0.9, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor(245, 158, 11, 20)))
        painter.drawRect(QRectF(ex, ey, ew, eh))
        painter.setFont(_scene_font(painter, elem, max(6.5, elem.font_size_pt * 0.8)))
        painter.setPen(QColor("#B45309"))
        painter.drawText(
            QRectF(ex + 2, ey, max(1.0, ew - 4), eh),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"[Missing: {elem.field_name}]",
        )
        painter.restore()
        return

    if not metrics.lines:
        return

    painter.save()
    font = _scene_font(painter, elem, metrics.effective_font_size_pt)
    painter.setFont(font)
    painter.setPen(QColor(elem.color_hex or "#1E293B"))

    ascent_mm = get_font_ascent_mm(
        elem.font_family, metrics.effective_font_size_pt, bold=elem.bold, italic=elem.italic
    )
    fm = painter.fontMetrics()

    for idx, line_text in enumerate(metrics.lines):
        baseline_mm = origin_y_mm + elem.y_mm + ascent_mm + idx * metrics.line_height_mm
        y_px = baseline_mm * PX_PER_MM
        text_w = fm.horizontalAdvance(line_text)
        if elem.alignment == "center":
            x_px = ex + (ew - text_w) / 2.0
        elif elem.alignment == "right":
            x_px = ex + (ew - text_w)
        else:
            x_px = ex
        painter.drawText(QPointF(x_px, y_px), line_text)

    painter.restore()


class EditableElementItem(QGraphicsRectItem):
    """Interactive draggable & resizable element box inside the Label Editor canvas."""

    HANDLE_SIZE = 7.0

    def __init__(
        self,
        elem: LabelElement,
        canvas: LabelDesignCanvas,
        label_w_mm: float,
        label_h_mm: float,
    ) -> None:
        super().__init__(0, 0, elem.width_mm * PX_PER_MM, elem.height_mm * PX_PER_MM)
        self.elem = elem
        self.canvas = canvas
        self.label_w_mm = label_w_mm
        self.label_h_mm = label_h_mm
        self._resizing = False
        self._resize_start_scene = QPointF()
        self._orig_rect = QRectF()
        self._syncing = False

        self.setPos(elem.x_mm * PX_PER_MM, elem.y_mm * PX_PER_MM)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def _handle_rect(self) -> QRectF:
        r = self.rect()
        hs = self.HANDLE_SIZE
        return QRectF(r.right() - hs, r.bottom() - hs, hs, hs)

    def hoverMoveEvent(self, event) -> None:
        if self._handle_rect().contains(event.pos()):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._handle_rect().contains(event.pos()):
            self._resizing = True
            self._resize_start_scene = event.scenePos()
            self._orig_rect = QRectF(self.rect())
            event.accept()
            return
        self._resizing = False
        super().mousePressEvent(event)
        self.canvas.elementSelected.emit(self.elem.element_id)

    def mouseMoveEvent(self, event) -> None:
        if self._resizing:
            delta = event.scenePos() - self._resize_start_scene
            new_w = max(5.0 * PX_PER_MM, self._orig_rect.width() + delta.x())
            new_h = max(3.0 * PX_PER_MM, self._orig_rect.height() + delta.y())
            self.prepareGeometryChange()
            self.setRect(0, 0, new_w, new_h)
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._resizing:
            self._resizing = False
            w_mm = round(self.rect().width() / PX_PER_MM, 2)
            h_mm = round(self.rect().height() / PX_PER_MM, 2)
            x_mm = round(self.pos().x() / PX_PER_MM, 2)
            y_mm = round(self.pos().y() / PX_PER_MM, 2)
            self.canvas.elementGeometryChanged.emit(self.elem.element_id, x_mm, y_mm, w_mm, h_mm)
            event.accept()
            return
        super().mouseReleaseEvent(event)
        x_mm = round(self.pos().x() / PX_PER_MM, 2)
        y_mm = round(self.pos().y() / PX_PER_MM, 2)
        w_mm = round(self.rect().width() / PX_PER_MM, 2)
        h_mm = round(self.rect().height() / PX_PER_MM, 2)
        self.canvas.elementGeometryChanged.emit(self.elem.element_id, x_mm, y_mm, w_mm, h_mm)

    def mouseDoubleClickEvent(self, event) -> None:
        self.canvas.request_inline_text_edit(self.elem)
        event.accept()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and not self._syncing:
            # Snap softly to 0.25 mm increments and keep reasonably near label canvas
            pt: QPointF = value
            snap = 0.25 * PX_PER_MM
            sx = round(pt.x() / snap) * snap
            sy = round(pt.y() / snap) * snap
            return QPointF(sx, sy)
        return super().itemChange(change, value)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        r = self.rect()
        metrics = compute_element_metrics(self.elem, auto_fit=False)

        # Element frame
        is_sel = self.isSelected()
        if metrics.has_overflow:
            border_color = QColor("#DC2626")
        elif is_sel:
            border_color = QColor("#1D4ED8")
        else:
            border_color = QColor("#94A3B8")

        pen_style = Qt.PenStyle.SolidLine if is_sel else Qt.PenStyle.DashLine
        painter.setPen(QPen(border_color, 1.1 if is_sel else 0.7, pen_style))
        painter.setBrush(QBrush(QColor(239, 246, 255, 45) if is_sel else Qt.BrushStyle.NoBrush))
        painter.drawRect(r)

        # Draw element text relative to item's local (0,0)
        local_elem = self.elem.clone()
        local_elem.x_mm = 0.0
        local_elem.y_mm = 0.0
        local_elem.width_mm = r.width() / PX_PER_MM
        local_elem.height_mm = r.height() / PX_PER_MM
        if not local_elem.text_value and local_elem.source_type == "field":
            local_elem.text_value = f"[{local_elem.field_name}]"
            local_elem.color_hex = "#64748B"
        elif not local_elem.text_value and local_elem.source_type == "pattern":
            local_elem.text_value = local_elem.pattern_text or "{Pattern}"
            local_elem.color_hex = "#64748B"

        paint_label_element(
            painter,
            local_elem,
            origin_x_mm=0.0,
            origin_y_mm=0.0,
            auto_fit=False,
            highlight_overflow=False,
            highlight_missing=False,
        )

        # Resize handle when selected
        if is_sel:
            painter.setPen(QPen(QColor("#1E40AF"), 1.0))
            painter.setBrush(QBrush(QColor("#2563EB")))
            painter.drawRect(self._handle_rect())


class LabelDesignCanvas(QGraphicsView):
    """Central interactive design canvas for editing a label in millimetres."""

    elementSelected = Signal(str)
    elementGeometryChanged = Signal(str, float, float, float, float)  # id, x_mm, y_mm, w_mm, h_mm
    elementTextEdited = Signal(str, str)  # id, new_text

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self.setBackgroundBrush(QBrush(QColor("#E2E8F0")))
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)

        self._zoom = 1.35
        self._template: LabelTemplate | None = None
        self._elements: list[LabelElement] = []
        self._items_by_id: dict[str, EditableElementItem] = {}
        self._selected_id: str | None = None
        self._global_mode: bool = False

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.4, min(4.0, zoom))
        self.resetTransform()
        self.scale(self._zoom, self._zoom)

    def zoom_in(self) -> float:
        self.set_zoom(self._zoom + 0.15)
        return self._zoom

    def zoom_out(self) -> float:
        self.set_zoom(self._zoom - 0.15)
        return self._zoom

    def fit_label(self) -> float:
        if not self._template:
            return self._zoom
        w = self._template.page_settings.label_width_mm * PX_PER_MM + 40
        h = self._template.page_settings.label_height_mm * PX_PER_MM + 40
        self.fitInView(QRectF(-20, -20, w, h), Qt.AspectRatioMode.KeepAspectRatio)
        self._zoom = self.transform().m11()
        return self._zoom

    def load_label(
        self,
        template: LabelTemplate,
        elements: list[LabelElement],
        selected_element_id: str | None = None,
        global_mode: bool = False,
    ) -> None:
        self._template = template
        self._elements = elements
        self._global_mode = global_mode
        self._items_by_id.clear()
        self._scene.clear()

        lw_mm = template.page_settings.label_width_mm
        lh_mm = template.page_settings.label_height_mm
        lw = lw_mm * PX_PER_MM
        lh = lh_mm * PX_PER_MM

        # Subtle desk margin around label
        self._scene.setSceneRect(-18 * PX_PER_MM, -14 * PX_PER_MM, lw + 36 * PX_PER_MM, lh + 28 * PX_PER_MM)

        # Label shadow & white card
        shadow = self._scene.addRect(
            QRectF(2.5, 2.5, lw, lh),
            QPen(Qt.PenStyle.NoPen),
            QBrush(QColor(15, 23, 42, 35)),
        )
        shadow.setZValue(-10)

        card = self._scene.addRect(
            QRectF(0, 0, lw, lh),
            QPen(QColor("#94A3B8"), 1.0),
            QBrush(QColor("#FFFFFF")),
        )
        card.setZValue(-5)

        # Internal padding guide box
        pl, pt, pw, ph = template.content_bounds_mm()
        pad_box = self._scene.addRect(
            QRectF(pl * PX_PER_MM, pt * PX_PER_MM, pw * PX_PER_MM, ph * PX_PER_MM),
            QPen(QColor("#CBD5E1"), 0.8, Qt.PenStyle.DotLine),
            QBrush(Qt.BrushStyle.NoBrush),
        )
        pad_box.setZValue(-3)

        # Millimetre rulers along top and left
        ruler_pen = QPen(QColor("#64748B"), 0.6)
        ruler_font = QFont("Segoe UI", 6)
        for mm_x in range(0, int(lw_mm) + 1, 5):
            x = mm_x * PX_PER_MM
            tick = 6.0 if mm_x % 10 == 0 else 3.0
            self._scene.addLine(x, -tick - 2, x, -2, ruler_pen).setZValue(-4)
            if mm_x % 10 == 0:
                txt = self._scene.addSimpleText(str(mm_x), ruler_font)
                txt.setBrush(QBrush(QColor("#475569")))
                txt.setPos(x - 4, -18)
                txt.setZValue(-4)

        for mm_y in range(0, int(lh_mm) + 1, 5):
            y = mm_y * PX_PER_MM
            tick = 6.0 if mm_y % 10 == 0 else 3.0
            self._scene.addLine(-tick - 2, y, -2, y, ruler_pen).setZValue(-4)
            if mm_y % 10 == 0:
                txt = self._scene.addSimpleText(str(mm_y), ruler_font)
                txt.setBrush(QBrush(QColor("#475569")))
                txt.setPos(-20, y - 6)
                txt.setZValue(-4)

        for pe in compute_label_render_positions(elements, template, auto_fit=False):
            elem = pe.element
            display_el = elem.clone()
            display_el.x_mm = pe.x_mm
            display_el.y_mm = pe.y_mm
            if template.flow_vertically and pe.metrics.required_height_mm > 0:
                display_el.height_mm = max(elem.height_mm, pe.metrics.required_height_mm + 0.5)
            item = EditableElementItem(display_el, self, lw_mm, lh_mm)
            self._scene.addItem(item)
            self._items_by_id[elem.element_id] = item
            if selected_element_id and elem.element_id == selected_element_id:
                item.setSelected(True)

        self.set_zoom(self._zoom)

    def select_element(self, element_id: str | None) -> None:
        self._selected_id = element_id
        for eid, item in self._items_by_id.items():
            item.setSelected(eid == element_id)

    def request_inline_text_edit(self, elem: LabelElement) -> None:
        current = elem.static_text if (self._global_mode and elem.source_type == "static") else elem.text_value
        if self._global_mode and elem.source_type == "field":
            label_prompt = (
                f"Element '{elem.name}' is linked to Excel column '{elem.field_name}'.\n"
                "Enter static override text (or switch to Static mode in the properties panel):"
            )
        else:
            label_prompt = f"Edit text for '{elem.name}':"
        text, ok = QInputDialog.getMultiLineText(self, "Edit Label Text", label_prompt, current)
        if ok:
            self.elementTextEdited.emit(elem.element_id, text)


class _SlotGraphicsItem(QGraphicsRectItem):
    """Clickable label slot on the full-page preview canvas."""

    def __init__(
        self,
        rect: QRectF,
        label: GeneratedLabel | None,
        template: LabelTemplate,
        slot_x_mm: float,
        slot_y_mm: float,
        auto_fit: bool,
        highlight_issues: bool,
        is_selected: bool,
        on_click,
    ) -> None:
        super().__init__(rect)
        self.label = label
        self.template = template
        self.slot_x_mm = slot_x_mm
        self.slot_y_mm = slot_y_mm
        self.auto_fit = auto_fit
        self.highlight_issues = highlight_issues
        self.is_selected = is_selected
        self.on_click = on_click
        if label:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event) -> None:
        if self.label and self.on_click:
            self.on_click(self.label.label_id)
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        r = self.rect()
        if self.label is None:
            painter.setPen(QPen(QColor("#CBD5E1"), 0.7, Qt.PenStyle.DotLine))
            painter.setBrush(QBrush(QColor("#F8FAFC")))
            painter.drawRect(r)
            return

        diag = evaluate_label_diagnostics(self.label, self.template, auto_fit=self.auto_fit)
        if self.is_selected:
            pen = QPen(QColor("#1D4ED8"), 1.6)
            fill = QColor("#EFF6FF")
        elif self.highlight_issues and diag.overflow_elements:
            pen = QPen(QColor("#DC2626"), 1.1)
            fill = QColor("#FEF2F2")
        elif self.highlight_issues and diag.missing_fields:
            pen = QPen(QColor("#D97706"), 1.0, Qt.PenStyle.DashLine)
            fill = QColor("#FFFBEB")
        else:
            pen = QPen(QColor("#CBD5E1"), 0.7, Qt.PenStyle.DashLine)
            fill = QColor("#FFFFFF")

        painter.setPen(pen)
        painter.setBrush(QBrush(fill))
        painter.drawRect(r)

        positioned = compute_label_render_positions(
            self.label.elements, self.template, auto_fit=self.auto_fit
        )
        for pe in positioned:
            render_el = pe.element.clone()
            render_el.x_mm = pe.x_mm
            render_el.y_mm = pe.y_mm
            paint_label_element(
                painter,
                render_el,
                origin_x_mm=self.slot_x_mm,
                origin_y_mm=self.slot_y_mm,
                auto_fit=self.auto_fit,
                highlight_overflow=self.highlight_issues and not self.template.flow_vertically,
                highlight_missing=self.highlight_issues,
            )


class PagePreviewCanvas(QGraphicsView):
    """Full-page or single-label realistic sheet preview matching PDF export geometry."""

    labelClicked = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self.setBackgroundBrush(QBrush(QColor("#CBD5E1")))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self._zoom = 0.65

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.2, min(3.5, zoom))
        self.resetTransform()
        self.scale(self._zoom, self._zoom)

    def zoom_in(self) -> float:
        self.set_zoom(self._zoom + 0.12)
        return self._zoom

    def zoom_out(self) -> float:
        self.set_zoom(self._zoom - 0.12)
        return self._zoom

    def fit_page(self) -> float:
        sr = self._scene.sceneRect()
        if sr.isValid() and not sr.isEmpty():
            self.fitInView(sr, Qt.AspectRatioMode.KeepAspectRatio)
            self._zoom = self.transform().m11()
        return self._zoom

    def render_page(
        self,
        template: LabelTemplate,
        page_slots_labels: list[GeneratedLabel | None],
        auto_fit: bool = False,
        highlight_issues: bool = True,
        selected_label_id: str | None = None,
        single_label: GeneratedLabel | None = None,
    ) -> None:
        self._scene.clear()

        if single_label is not None:
            lw = template.page_settings.label_width_mm * PX_PER_MM
            lh = template.page_settings.label_height_mm * PX_PER_MM
            self._scene.setSceneRect(-12 * PX_PER_MM, -12 * PX_PER_MM, lw + 24 * PX_PER_MM, lh + 24 * PX_PER_MM)
            self._scene.addRect(
                QRectF(2.5, 2.5, lw, lh),
                QPen(Qt.PenStyle.NoPen),
                QBrush(QColor(15, 23, 42, 40)),
            )
            item = _SlotGraphicsItem(
                QRectF(0, 0, lw, lh),
                single_label,
                template,
                0.0,
                0.0,
                auto_fit,
                highlight_issues,
                True,
                lambda lid: self.labelClicked.emit(lid),
            )
            self._scene.addItem(item)
            self.set_zoom(self._zoom)
            return

        geom = compute_label_slot_positions(template.page_settings)
        pw = geom.page_width_mm * PX_PER_MM
        ph = geom.page_height_mm * PX_PER_MM
        self._scene.setSceneRect(-10 * PX_PER_MM, -10 * PX_PER_MM, pw + 20 * PX_PER_MM, ph + 20 * PX_PER_MM)

        # Paper shadow & sheet
        self._scene.addRect(
            QRectF(3.0, 3.0, pw, ph),
            QPen(Qt.PenStyle.NoPen),
            QBrush(QColor(15, 23, 42, 45)),
        )
        self._scene.addRect(
            QRectF(0, 0, pw, ph),
            QPen(QColor("#64748B"), 1.0),
            QBrush(QColor("#FFFFFF")),
        )

        # Page margin guides
        ps = template.page_settings
        ml = ps.margin_left_mm * PX_PER_MM
        mt = ps.margin_top_mm * PX_PER_MM
        mr = ps.margin_right_mm * PX_PER_MM
        mb = ps.margin_bottom_mm * PX_PER_MM
        self._scene.addRect(
            QRectF(ml, mt, max(1.0, pw - ml - mr), max(1.0, ph - mt - mb)),
            QPen(QColor("#E2E8F0"), 0.8, Qt.PenStyle.DotLine),
            QBrush(Qt.BrushStyle.NoBrush),
        )

        for idx, slot in enumerate(geom.slots):
            lbl = page_slots_labels[idx] if idx < len(page_slots_labels) else None
            rect = QRectF(
                slot.x_mm * PX_PER_MM,
                slot.y_mm * PX_PER_MM,
                slot.width_mm * PX_PER_MM,
                slot.height_mm * PX_PER_MM,
            )
            item = _SlotGraphicsItem(
                rect,
                lbl,
                template,
                slot.x_mm,
                slot.y_mm,
                auto_fit,
                highlight_issues,
                bool(lbl and lbl.label_id == selected_label_id),
                lambda lid: self.labelClicked.emit(lid),
            )
            self._scene.addItem(item)

        self.set_zoom(self._zoom)
