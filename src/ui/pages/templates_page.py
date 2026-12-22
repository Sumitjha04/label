"""Label Template Designer page with precision mm controls and sheet schematic (Module D)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.constants import ORIENTATIONS, PAGE_SIZES_MM
from src.models.template import (
    LabelTemplate,
    PageSettings,
    build_default_elements,
    new_id,
)
from src.services.layout_engine import compute_label_slot_positions
from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon
from src.ui.widgets.numeric_mm_spin import MmSpinBox


class SheetSchematicWidget(QWidget):
    """Live miniature physical sheet diagram showing margins, label grid, and dimensions."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 340)
        self._template: LabelTemplate | None = None

    def set_template(self, template: LabelTemplate | None) -> None:
        self._template = template
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#E2E8F0"))

        if not self._template:
            painter.end()
            return

        geom = compute_label_slot_positions(self._template.page_settings)
        pw = max(10.0, geom.page_width_mm)
        ph = max(10.0, geom.page_height_mm)

        avail_w = max(40.0, self.width() - 36.0)
        avail_h = max(40.0, self.height() - 48.0)
        scale = min(avail_w / pw, avail_h / ph)

        draw_w = pw * scale
        draw_h = ph * scale
        ox = (self.width() - draw_w) / 2.0
        oy = (self.height() - draw_h - 16.0) / 2.0

        # Shadow + sheet
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(15, 23, 42, 40)))
        painter.drawRect(QRectF(ox + 3, oy + 3, draw_w, draw_h))

        painter.setPen(QPen(QColor("#64748B"), 1.0))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRect(QRectF(ox, oy, draw_w, draw_h))

        # Margin guide
        ps = self._template.page_settings
        mx = ox + ps.margin_left_mm * scale
        my = oy + ps.margin_top_mm * scale
        mw = max(1.0, (pw - ps.margin_left_mm - ps.margin_right_mm) * scale)
        mh = max(1.0, (ph - ps.margin_top_mm - ps.margin_bottom_mm) * scale)
        painter.setPen(QPen(QColor("#CBD5E1"), 0.8, Qt.PenStyle.DotLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(mx, my, mw, mh))

        # Slots
        errors = ps.validate()
        slot_color = QColor("#EF4444") if errors else QColor("#2563EB")
        slot_fill = QColor(239, 68, 68, 25) if errors else QColor(219, 234, 254, 90)
        painter.setPen(QPen(slot_color, 0.9))
        painter.setBrush(QBrush(slot_fill))

        for slot in geom.slots:
            sr = QRectF(
                ox + slot.x_mm * scale,
                oy + slot.y_mm * scale,
                slot.width_mm * scale,
                slot.height_mm * scale,
            )
            painter.drawRect(sr)

        # Caption
        painter.setPen(QColor("#334155"))
        caption = (
            f"{ps.page_size_name} ({pw:.1f} x {ph:.1f} mm) | "
            f"{ps.columns} cols x {ps.rows} rows = {ps.labels_per_page()} labels/sheet"
        )
        painter.drawText(
            QRectF(8, oy + draw_h + 6, self.width() - 16, 20),
            Qt.AlignmentFlag.AlignCenter,
            caption,
        )
        painter.end()


class TemplatesPage(QWidget):
    """Create, edit, duplicate, rename, delete, and apply label sheet templates."""

    templateAppliedToProject = Signal(str)

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self._current_template: LabelTemplate | None = None
        self._loading_form = False
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel: Saved Templates List
        left_card = QFrame()
        left_card.setMinimumWidth(290)
        left_card.setMaximumWidth(360)
        left_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(12, 12, 12, 12)
        left_lay.setSpacing(8)

        lbl_list = QLabel("Label Templates Library")
        lbl_list.setStyleSheet("font-size: 10.5pt; font-weight: 600; color: #0F172A; border: none;")
        left_lay.addWidget(lbl_list)

        self.template_list = QListWidget()
        self.template_list.currentItemChanged.connect(self._on_list_selection_changed)
        left_lay.addWidget(self.template_list, 1)

        btn_grid_top = QHBoxLayout()
        btn_new = QPushButton(" New")
        btn_new.setProperty("class", "PrimaryButton")
        btn_new.setIcon(get_ui_icon("plus", "#FFFFFF"))
        btn_new.clicked.connect(self._create_new_template)

        btn_dup = QPushButton(" Duplicate")
        btn_dup.setIcon(get_ui_icon("copy", "#334155"))
        btn_dup.clicked.connect(self._duplicate_template)

        btn_grid_top.addWidget(btn_new)
        btn_grid_top.addWidget(btn_dup)
        left_lay.addLayout(btn_grid_top)

        btn_grid_bot = QHBoxLayout()
        btn_rename = QPushButton("Rename")
        btn_rename.clicked.connect(self._rename_template)
        btn_delete = QPushButton("Delete")
        btn_delete.setProperty("class", "DangerButton")
        btn_delete.clicked.connect(self._delete_template)
        btn_grid_bot.addWidget(btn_rename)
        btn_grid_bot.addWidget(btn_delete)
        left_lay.addLayout(btn_grid_bot)

        splitter.addWidget(left_card)

        # Center Panel: Precision Millimetre Configuration Form
        form_card = QFrame()
        form_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        form_outer = QVBoxLayout(form_card)
        form_outer.setContentsMargins(14, 12, 14, 12)
        form_outer.setSpacing(10)

        hdr_row = QHBoxLayout()
        lbl_form = QLabel("Physical Sheet & Label Dimensions (mm)")
        lbl_form.setStyleSheet("font-size: 10.5pt; font-weight: 600; color: #0F172A; border: none;")
        hdr_row.addWidget(lbl_form, 1)

        btn_apply_proj = QPushButton("Use in Active Project")
        btn_apply_proj.clicked.connect(self._apply_to_active_project)
        btn_save = QPushButton(" Save Template")
        btn_save.setProperty("class", "PrimaryButton")
        btn_save.setIcon(get_ui_icon("save", "#FFFFFF"))
        btn_save.clicked.connect(self._save_current_template)
        hdr_row.addWidget(btn_apply_proj)
        hdr_row.addWidget(btn_save)
        form_outer.addLayout(hdr_row)

        self.validation_banner = QLabel()
        self.validation_banner.setWordWrap(True)
        self.validation_banner.hide()
        form_outer.addWidget(self.validation_banner)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_body = QWidget()
        body_lay = QVBoxLayout(form_body)
        body_lay.setSpacing(12)

        # Identity
        grp_id = QGroupBox("Template Information")
        f_id = QFormLayout(grp_id)
        self.name_edit = QLineEdit()
        self.desc_edit = QLineEdit()
        self.name_edit.textChanged.connect(self._on_form_changed)
        self.desc_edit.textChanged.connect(self._on_form_changed)
        f_id.addRow("Template Name:", self.name_edit)
        f_id.addRow("Description:", self.desc_edit)
        body_lay.addWidget(grp_id)

        # Paper Settings
        grp_page = QGroupBox("Paper Size & Orientation")
        f_page = QFormLayout(grp_page)
        self.page_size_combo = QComboBox()
        self.page_size_combo.addItems(list(PAGE_SIZES_MM.keys()))
        self.page_size_combo.currentTextChanged.connect(self._on_page_size_changed)

        self.orientation_combo = QComboBox()
        self.orientation_combo.addItems(list(ORIENTATIONS))
        self.orientation_combo.currentTextChanged.connect(self._on_form_changed)

        self.custom_w_spin = MmSpinBox(20.0, 1000.0, 1.0)
        self.custom_h_spin = MmSpinBox(20.0, 1000.0, 1.0)
        self.custom_w_spin.valueChanged.connect(self._on_form_changed)
        self.custom_h_spin.valueChanged.connect(self._on_form_changed)

        dim_row = QHBoxLayout()
        dim_row.addWidget(QLabel("W:"))
        dim_row.addWidget(self.custom_w_spin)
        dim_row.addWidget(QLabel("H:"))
        dim_row.addWidget(self.custom_h_spin)

        f_page.addRow("Paper Size:", self.page_size_combo)
        f_page.addRow("Orientation:", self.orientation_combo)
        f_page.addRow("Paper Dimensions:", dim_row)
        body_lay.addWidget(grp_page)

        # Page Margins
        grp_margins = QGroupBox("Page Margins (mm)")
        f_m = QFormLayout(grp_margins)
        self.m_top_spin = MmSpinBox(0.0, 150.0, 0.5)
        self.m_bot_spin = MmSpinBox(0.0, 150.0, 0.5)
        self.m_left_spin = MmSpinBox(0.0, 150.0, 0.5)
        self.m_right_spin = MmSpinBox(0.0, 150.0, 0.5)
        for sp in (self.m_top_spin, self.m_bot_spin, self.m_left_spin, self.m_right_spin):
            sp.valueChanged.connect(self._on_form_changed)

        row_tb = QHBoxLayout()
        row_tb.addWidget(QLabel("Top:"))
        row_tb.addWidget(self.m_top_spin)
        row_tb.addWidget(QLabel("Bottom:"))
        row_tb.addWidget(self.m_bot_spin)

        row_lr = QHBoxLayout()
        row_lr.addWidget(QLabel("Left:"))
        row_lr.addWidget(self.m_left_spin)
        row_lr.addWidget(QLabel("Right:"))
        row_lr.addWidget(self.m_right_spin)

        f_m.addRow("Vertical Margins:", row_tb)
        f_m.addRow("Horizontal Margins:", row_lr)
        body_lay.addWidget(grp_margins)

        # Label Grid & Dimensions
        grp_grid = QGroupBox("Label Grid, Dimensions & Spacing (mm)")
        f_g = QFormLayout(grp_grid)

        self.cols_spin = QSpinBox()
        self.cols_spin.setRange(1, 20)
        self.rows_spin = QSpinBox()
        self.rows_spin.setRange(1, 40)
        self.cols_spin.valueChanged.connect(self._on_form_changed)
        self.rows_spin.valueChanged.connect(self._on_form_changed)

        row_cr = QHBoxLayout()
        row_cr.addWidget(QLabel("Columns:"))
        row_cr.addWidget(self.cols_spin)
        row_cr.addWidget(QLabel("Rows:"))
        row_cr.addWidget(self.rows_spin)

        self.lbl_w_spin = MmSpinBox(5.0, 500.0, 0.5)
        self.lbl_h_spin = MmSpinBox(5.0, 500.0, 0.5)
        self.h_gap_spin = MmSpinBox(0.0, 100.0, 0.5)
        self.v_gap_spin = MmSpinBox(0.0, 100.0, 0.5)
        self.off_x_spin = MmSpinBox(-50.0, 50.0, 0.25)
        self.off_y_spin = MmSpinBox(-50.0, 50.0, 0.25)
        for sp in (
            self.lbl_w_spin,
            self.lbl_h_spin,
            self.h_gap_spin,
            self.v_gap_spin,
            self.off_x_spin,
            self.off_y_spin,
        ):
            sp.valueChanged.connect(self._on_form_changed)

        row_wh = QHBoxLayout()
        row_wh.addWidget(QLabel("Width:"))
        row_wh.addWidget(self.lbl_w_spin)
        row_wh.addWidget(QLabel("Height:"))
        row_wh.addWidget(self.lbl_h_spin)

        row_gap = QHBoxLayout()
        row_gap.addWidget(QLabel("Horizontal:"))
        row_gap.addWidget(self.h_gap_spin)
        row_gap.addWidget(QLabel("Vertical:"))
        row_gap.addWidget(self.v_gap_spin)

        row_off = QHBoxLayout()
        row_off.addWidget(QLabel("X Offset:"))
        row_off.addWidget(self.off_x_spin)
        row_off.addWidget(QLabel("Y Offset:"))
        row_off.addWidget(self.off_y_spin)

        f_g.addRow("Grid Count:", row_cr)
        f_g.addRow("Label Size:", row_wh)
        f_g.addRow("Label Spacing:", row_gap)
        f_g.addRow("Sheet Calibration:", row_off)
        body_lay.addWidget(grp_grid)

        # Label Internal Padding
        grp_pad = QGroupBox("Internal Label Padding (mm)")
        f_p = QFormLayout(grp_pad)
        self.pad_top_spin = MmSpinBox(0.0, 40.0, 0.5)
        self.pad_bot_spin = MmSpinBox(0.0, 40.0, 0.5)
        self.pad_left_spin = MmSpinBox(0.0, 40.0, 0.5)
        self.pad_right_spin = MmSpinBox(0.0, 40.0, 0.5)
        for sp in (self.pad_top_spin, self.pad_bot_spin, self.pad_left_spin, self.pad_right_spin):
            sp.valueChanged.connect(self._on_form_changed)

        row_ptb = QHBoxLayout()
        row_ptb.addWidget(QLabel("Top:"))
        row_ptb.addWidget(self.pad_top_spin)
        row_ptb.addWidget(QLabel("Bottom:"))
        row_ptb.addWidget(self.pad_bot_spin)

        row_plr = QHBoxLayout()
        row_plr.addWidget(QLabel("Left:"))
        row_plr.addWidget(self.pad_left_spin)
        row_plr.addWidget(QLabel("Right:"))
        row_plr.addWidget(self.pad_right_spin)

        f_p.addRow("Top / Bottom:", row_ptb)
        f_p.addRow("Left / Right:", row_plr)

        self.flow_vert_chk = QCheckBox("Auto-stack elements vertically (prevent line-wrap overlap)")
        self.flow_vert_chk.toggled.connect(self._on_form_changed)
        self.elem_gap_spin = MmSpinBox(0.0, 20.0, 0.25)
        self.elem_gap_spin.valueChanged.connect(self._on_form_changed)
        f_p.addRow("Line Flow:", self.flow_vert_chk)
        f_p.addRow("Element Gap:", self.elem_gap_spin)
        body_lay.addWidget(grp_pad)
        body_lay.addStretch(1)

        scroll.setWidget(form_body)
        form_outer.addWidget(scroll, 1)
        splitter.addWidget(form_card)

        # Right Panel: Live Sheet Schematic
        right_card = QFrame()
        right_card.setMinimumWidth(280)
        right_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(12, 12, 12, 12)
        right_lay.setSpacing(8)
        lbl_sch = QLabel("Sheet Layout Schematic")
        lbl_sch.setStyleSheet("font-size: 10.5pt; font-weight: 600; color: #0F172A; border: none;")
        right_lay.addWidget(lbl_sch)
        self.schematic = SheetSchematicWidget()
        right_lay.addWidget(self.schematic, 1)

        splitter.addWidget(right_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 1)
        root.addWidget(splitter, 1)

    def refresh(self, select_id: str | None = None) -> None:
        target_id = select_id or (self._current_template.template_id if self._current_template else None)
        self.template_list.blockSignals(True)
        self.template_list.clear()
        templates = self.db.list_templates()
        selected_row = 0
        for idx, tpl in enumerate(templates):
            tag = "Built-in" if tpl.is_builtin else "Custom"
            item = QListWidgetItem(
                f"{tpl.name}\n{tpl.page_settings.columns}x{tpl.page_settings.rows} | "
                f"{tpl.page_settings.label_width_mm:.1f} x {tpl.page_settings.label_height_mm:.1f} mm [{tag}]"
            )
            item.setData(Qt.ItemDataRole.UserRole, tpl.template_id)
            self.template_list.addItem(item)
            if target_id and tpl.template_id == target_id:
                selected_row = idx
        self.template_list.blockSignals(False)

        if templates:
            self.template_list.setCurrentRow(selected_row)
            tid = self.template_list.item(selected_row).data(Qt.ItemDataRole.UserRole)
            self.select_template(tid)

    def select_template(self, template_id: str) -> None:
        tpl = self.db.get_template(template_id)
        if not tpl:
            return
        self._current_template = tpl
        self._populate_form(tpl)
        for idx in range(self.template_list.count()):
            item = self.template_list.item(idx)
            if item.data(Qt.ItemDataRole.UserRole) == template_id:
                self.template_list.blockSignals(True)
                self.template_list.setCurrentRow(idx)
                self.template_list.blockSignals(False)
                break

    def _on_list_selection_changed(self, current: QListWidgetItem | None, _prev) -> None:
        if not current:
            return
        tid = current.data(Qt.ItemDataRole.UserRole)
        if tid:
            self.select_template(tid)

    def _populate_form(self, tpl: LabelTemplate) -> None:
        self._loading_form = True
        try:
            ps = tpl.page_settings
            self.name_edit.setText(tpl.name)
            self.desc_edit.setText(tpl.description)

            self.page_size_combo.setCurrentText(
                ps.page_size_name if ps.page_size_name in PAGE_SIZES_MM else "Custom"
            )
            self.orientation_combo.setCurrentText(ps.orientation)

            is_custom = ps.page_size_name == "Custom"
            base_w, base_h = (
                (ps.custom_width_mm, ps.custom_height_mm)
                if is_custom
                else PAGE_SIZES_MM.get(ps.page_size_name, (210.0, 297.0))
            )
            self.custom_w_spin.setValue(base_w)
            self.custom_h_spin.setValue(base_h)
            self.custom_w_spin.setEnabled(is_custom)
            self.custom_h_spin.setEnabled(is_custom)

            self.m_top_spin.setValue(ps.margin_top_mm)
            self.m_bot_spin.setValue(ps.margin_bottom_mm)
            self.m_left_spin.setValue(ps.margin_left_mm)
            self.m_right_spin.setValue(ps.margin_right_mm)

            self.cols_spin.setValue(ps.columns)
            self.rows_spin.setValue(ps.rows)
            self.lbl_w_spin.setValue(ps.label_width_mm)
            self.lbl_h_spin.setValue(ps.label_height_mm)
            self.h_gap_spin.setValue(ps.horizontal_gap_mm)
            self.v_gap_spin.setValue(ps.vertical_gap_mm)
            self.off_x_spin.setValue(ps.offset_x_mm)
            self.off_y_spin.setValue(ps.offset_y_mm)

            self.pad_top_spin.setValue(tpl.padding_top_mm)
            self.pad_bot_spin.setValue(tpl.padding_bottom_mm)
            self.pad_left_spin.setValue(tpl.padding_left_mm)
            self.pad_right_spin.setValue(tpl.padding_right_mm)
            self.flow_vert_chk.setChecked(tpl.flow_vertically)
            self.elem_gap_spin.setValue(tpl.element_gap_mm)
        finally:
            self._loading_form = False

        self._update_validation_and_schematic()

    def _on_page_size_changed(self, size_name: str) -> None:
        if self._loading_form:
            return
        is_custom = size_name == "Custom"
        self.custom_w_spin.setEnabled(is_custom)
        self.custom_h_spin.setEnabled(is_custom)
        if not is_custom and size_name in PAGE_SIZES_MM:
            w, h = PAGE_SIZES_MM[size_name]
            self._loading_form = True
            self.custom_w_spin.setValue(w)
            self.custom_h_spin.setValue(h)
            self._loading_form = False
        self._on_form_changed()

    def _on_form_changed(self) -> None:
        if self._loading_form or not self._current_template:
            return
        tpl = self._current_template
        tpl.name = self.name_edit.text().strip() or "Untitled Template"
        tpl.description = self.desc_edit.text().strip()

        ps = tpl.page_settings
        ps.page_size_name = self.page_size_combo.currentText()
        ps.orientation = self.orientation_combo.currentText()
        ps.custom_width_mm = self.custom_w_spin.value()
        ps.custom_height_mm = self.custom_h_spin.value()
        ps.margin_top_mm = self.m_top_spin.value()
        ps.margin_bottom_mm = self.m_bot_spin.value()
        ps.margin_left_mm = self.m_left_spin.value()
        ps.margin_right_mm = self.m_right_spin.value()
        ps.columns = self.cols_spin.value()
        ps.rows = self.rows_spin.value()
        ps.label_width_mm = self.lbl_w_spin.value()
        ps.label_height_mm = self.lbl_h_spin.value()
        ps.horizontal_gap_mm = self.h_gap_spin.value()
        ps.vertical_gap_mm = self.v_gap_spin.value()
        ps.offset_x_mm = self.off_x_spin.value()
        ps.offset_y_mm = self.off_y_spin.value()

        tpl.padding_top_mm = self.pad_top_spin.value()
        tpl.padding_bottom_mm = self.pad_bot_spin.value()
        tpl.padding_left_mm = self.pad_left_spin.value()
        tpl.padding_right_mm = self.pad_right_spin.value()
        tpl.flow_vertically = self.flow_vert_chk.isChecked()
        tpl.element_gap_mm = self.elem_gap_spin.value()

        self._update_validation_and_schematic()

    def _update_validation_and_schematic(self) -> None:
        if not self._current_template:
            return
        errors = self._current_template.validate()
        if errors:
            self.validation_banner.setProperty("class", "WarningBanner")
            self.validation_banner.setStyleSheet(
                "background-color: #FEF3C7; color: #92400E; border: 1px solid #F59E0B; border-radius: 4px; padding: 6px 10px;"
            )
            self.validation_banner.setText("\n".join(errors))
            self.validation_banner.show()
        else:
            self.validation_banner.hide()
        self.schematic.set_template(self._current_template)

    def _save_current_template(self) -> bool:
        if not self._current_template:
            return False
        self._on_form_changed()
        errors = self._current_template.validate()
        if errors:
            reply = QMessageBox.warning(
                self,
                "Layout Validation Warning",
                "The template has dimension warnings:\n\n"
                + "\n".join(errors)
                + "\n\nSave anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False

        self.db.save_template(self._current_template)
        self.refresh(select_id=self._current_template.template_id)
        QMessageBox.information(
            self, "Template Saved", f"Template '{self._current_template.name}' saved."
        )
        return True

    def _create_new_template(self) -> None:
        name, ok = QInputDialog.getText(
            self, "New Label Template", "Enter template name:", text="Custom A4 Label Sheet"
        )
        if not ok or not name.strip():
            return
        ps = PageSettings()
        tpl = LabelTemplate(
            template_id=new_id("tpl"),
            name=name.strip(),
            description="Custom label sheet template",
            page_settings=ps,
            elements=build_default_elements(ps.label_width_mm, ps.label_height_mm),
            is_builtin=False,
        )
        self.db.save_template(tpl)
        self.refresh(select_id=tpl.template_id)

    def _duplicate_template(self) -> None:
        if not self._current_template:
            return
        dup = self.db.duplicate_template(self._current_template.template_id)
        if dup:
            self.refresh(select_id=dup.template_id)

    def _rename_template(self) -> None:
        if not self._current_template:
            return
        new_name, ok = QInputDialog.getText(
            self, "Rename Template", "Enter new template name:", text=self._current_template.name
        )
        if not ok or not new_name.strip():
            return
        cleaned = new_name.strip()
        if self.db.template_name_exists(cleaned, exclude_id=self._current_template.template_id):
            QMessageBox.warning(self, "Duplicate Name", f"A template named '{cleaned}' already exists.")
            return
        self._current_template.name = cleaned
        self.db.save_template(self._current_template)
        self.refresh(select_id=self._current_template.template_id)

    def _delete_template(self) -> None:
        if not self._current_template:
            return
        if len(self.db.list_templates()) <= 1:
            QMessageBox.warning(self, "Cannot Delete", "At least one label template must remain.")
            return
        reply = QMessageBox.question(
            self,
            "Delete Template",
            f"Delete template '{self._current_template.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_template(self._current_template.template_id)
            self._current_template = None
            self.refresh()

    def _apply_to_active_project(self) -> None:
        if not self._current_template:
            return
        if self._save_current_template():
            self.templateAppliedToProject.emit(self._current_template.template_id)
