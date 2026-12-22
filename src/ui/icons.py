"""Sharp geometric corporate vector icons drawn via QPainter (zero external dependencies)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def _render_icon(draw_fn, size: int = 20, color: str = "#334155") -> QIcon:
    icon = QIcon()
    for scale in (1, 2):
        px_size = size * scale
        pm = QPixmap(px_size, px_size)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.scale(scale, scale)
        pen = QPen(QColor(color), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        draw_fn(painter, size, QColor(color))
        painter.end()
        icon.addPixmap(pm)
    return icon


def get_ui_icon(name: str, color: str = "#334155", size: int = 18) -> QIcon:
    """Return a crisp corporate icon by semantic name."""

    def draw_dashboard(p: QPainter, s: int, c: QColor) -> None:
        m = 2.5
        w = (s - m * 2 - 2.5) / 2.0
        p.drawRoundedRect(QRectF(m, m, w, w), 1.5, 1.5)
        p.drawRoundedRect(QRectF(m + w + 2.5, m, w, w), 1.5, 1.5)
        p.drawRoundedRect(QRectF(m, m + w + 2.5, w, w), 1.5, 1.5)
        p.drawRoundedRect(QRectF(m + w + 2.5, m + w + 2.5, w, w), 1.5, 1.5)

    def draw_projects(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(2.5, 4.0, s - 5.0, s - 6.5), 1.5, 1.5)
        p.drawLine(QPointF(2.5, 7.5), QPointF(s - 2.5, 7.5))
        p.drawLine(QPointF(6.5, 4.0), QPointF(8.0, 2.5))
        p.drawLine(QPointF(2.5, 4.0), QPointF(6.5, 4.0))

    def draw_import(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(3.0, 2.5, s - 6.0, s - 5.0), 1.5, 1.5)
        p.drawLine(QPointF(3.0, 6.5), QPointF(s - 3.0, 6.5))
        p.drawLine(QPointF(3.0, 10.5), QPointF(s - 3.0, 10.5))
        p.drawLine(QPointF(8.0, 6.5), QPointF(8.0, s - 2.5))

    def draw_templates(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(3.0, 2.5, s - 6.0, s - 5.0), 1.5, 1.5)
        p.drawRect(QRectF(5.2, 5.0, 3.2, 3.0))
        p.drawRect(QRectF(9.8, 5.0, 3.2, 3.0))
        p.drawRect(QRectF(5.2, 9.8, 3.2, 3.0))
        p.drawRect(QRectF(9.8, 9.8, 3.2, 3.0))

    def draw_editor(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(2.5, 3.5, s - 5.0, s - 7.0), 1.5, 1.5)
        p.drawLine(QPointF(5.5, 7.5), QPointF(12.5, 7.5))
        p.drawLine(QPointF(5.5, 10.5), QPointF(10.5, 10.5))

    def draw_preview(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(3.5, 2.5, s - 7.0, s - 5.0), 1.5, 1.5)
        p.drawEllipse(QPointF(s / 2.0, s / 2.0), 2.5, 2.5)
        p.drawLine(QPointF(s / 2.0 + 1.8, s / 2.0 + 1.8), QPointF(s - 3.5, s - 3.0))

    def draw_print(p: QPainter, s: int, c: QColor) -> None:
        p.drawRect(QRectF(5.0, 2.5, s - 10.0, 4.0))
        p.drawRoundedRect(QRectF(2.5, 6.5, s - 5.0, 6.5), 1.2, 1.2)
        p.drawRect(QRectF(5.0, 10.5, s - 10.0, 5.0))

    def draw_pdf(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(3.5, 2.5, s - 7.0, s - 5.0), 1.5, 1.5)
        p.drawLine(QPointF(s / 2.0, 6.0), QPointF(s / 2.0, 12.0))
        p.drawLine(QPointF(s / 2.0 - 2.5, 9.5), QPointF(s / 2.0, 12.0))
        p.drawLine(QPointF(s / 2.0 + 2.5, 9.5), QPointF(s / 2.0, 12.0))

    def draw_plus(p: QPainter, s: int, c: QColor) -> None:
        p.drawLine(QPointF(s / 2.0, 4.0), QPointF(s / 2.0, s - 4.0))
        p.drawLine(QPointF(4.0, s / 2.0), QPointF(s - 4.0, s / 2.0))

    def draw_save(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(3.0, 3.0, s - 6.0, s - 6.0), 1.5, 1.5)
        p.drawRect(QRectF(5.5, 3.0, s - 11.0, 4.5))
        p.drawRect(QRectF(5.5, 10.5, s - 11.0, 4.5))

    def draw_trash(p: QPainter, s: int, c: QColor) -> None:
        p.drawLine(QPointF(3.5, 5.0), QPointF(s - 3.5, 5.0))
        p.drawLine(QPointF(7.0, 5.0), QPointF(7.5, 3.0))
        p.drawLine(QPointF(s - 7.0, 5.0), QPointF(s - 7.5, 3.0))
        p.drawLine(QPointF(7.5, 3.0), QPointF(s - 7.5, 3.0))
        p.drawRoundedRect(QRectF(5.0, 5.0, s - 10.0, s - 7.5), 1.0, 1.0)

    def draw_copy(p: QPainter, s: int, c: QColor) -> None:
        p.drawRoundedRect(QRectF(6.0, 6.0, s - 9.0, s - 9.0), 1.2, 1.2)
        p.drawLine(QPointF(4.0, 12.0), QPointF(4.0, 3.5))
        p.drawLine(QPointF(4.0, 3.5), QPointF(12.5, 3.5))

    def draw_backup(p: QPainter, s: int, c: QColor) -> None:
        p.drawEllipse(QRectF(4.0, 3.0, s - 8.0, 4.0))
        p.drawLine(QPointF(4.0, 5.0), QPointF(4.0, s - 5.0))
        p.drawLine(QPointF(s - 4.0, 5.0), QPointF(s - 4.0, s - 5.0))
        p.drawArc(QRectF(4.0, s - 7.0, s - 8.0, 4.0), 180 * 16, 180 * 16)

    mapping = {
        "dashboard": draw_dashboard,
        "projects": draw_projects,
        "import": draw_import,
        "templates": draw_templates,
        "editor": draw_editor,
        "preview": draw_preview,
        "print": draw_print,
        "pdf": draw_pdf,
        "plus": draw_plus,
        "save": draw_save,
        "trash": draw_trash,
        "copy": draw_copy,
        "backup": draw_backup,
    }
    fn = mapping.get(name, draw_editor)
    return _render_icon(fn, size=size, color=color)
