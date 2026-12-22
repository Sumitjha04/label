"""Visual Label Editor (Individual & Global Modes) and Label Generation page (Modules E & F)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.constants import AVAILABLE_FONT_FAMILIES, DEFAULT_MAPPING_FIELDS
from src.models.project import GeneratedLabel, Project
from src.models.template import LabelElement, new_id
from src.services.label_generator import (
    auto_fit_label_elements,
    build_label_from_template,
    generate_labels_for_project,
    recompute_label_positions,
    reset_label_to_template,
    resolve_element_text,
    sync_template_to_labels,
)
from src.services.layout_engine import evaluate_label_diagnostics
from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon
from src.ui.widgets.label_canvas import LabelDesignCanvas
from src.ui.widgets.numeric_mm_spin import MmSpinBox


class LabelEditorPage(QWidget):
    """Visual label editor with Individual vs Global editing modes and precision controls."""

    projectUpdated = Signal()
    openPreviewRequested = Signal()

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.project: Project | None = None
        self._global_mode: bool = False
        self._selected_label_id: str | None = None
        self._selected_element_id: str | None = None
        self._loading_inspector = False
        self._updating_list = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Top Mode & Action Toolbar
        top_card = QFrame()
        top_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        top_lay = QHBoxLayout(top_card)
        top_lay.setContentsMargins(12, 8, 12, 8)
        top_lay.setSpacing(8)

        lbl_mode = QLabel("Editing Mode:")
        lbl_mode.setStyleSheet("font-weight: 600; border: none;")
        top_lay.addWidget(lbl_mode)

        self.btn_mode_individual = QPushButton("Individual Label Editing")
        self.btn_mode_individual.setCheckable(True)
        self.btn_mode_individual.setChecked(True)
        self.btn_mode_individual.setProperty("class", "ToggleButton")

        self.btn_mode_global = QPushButton("Global Template Editing")
        self.btn_mode_global.setCheckable(True)
        self.btn_mode_global.setProperty("class", "ToggleButton")

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_group.addButton(self.btn_mode_individual)
        self._mode_group.addButton(self.btn_mode_global)
        self.btn_mode_individual.clicked.connect(lambda: self._set_editing_mode(False))
        self.btn_mode_global.clicked.connect(lambda: self._set_editing_mode(True))

        top_lay.addWidget(self.btn_mode_individual)
        top_lay.addWidget(self.btn_mode_global)

        self.mode_hint_label = QLabel("Changes apply only to the selected label.")
        self.mode_hint_label.setStyleSheet("color: #475569; font-size: 8.5pt; border: none;")
        top_lay.addWidget(self.mode_hint_label, 1)

        self.template_combo = QComboBox()
        self.template_combo.setMinimumWidth(210)
        btn_switch_tpl = QPushButton("Apply Template")
        btn_switch_tpl.clicked.connect(self._apply_selected_template_to_project)

        btn_regen = QPushButton("Regenerate Labels")
        btn_regen.clicked.connect(self._regenerate_labels)

        btn_autofit_all = QPushButton("Auto-Fit Long Text")
        btn_autofit_all.clicked.connect(self._auto_fit_all_labels)

        btn_preview = QPushButton("Live Preview && Export ->")
        btn_preview.setProperty("class", "PrimaryButton")
        btn_preview.clicked.connect(self.openPreviewRequested.emit)

        top_lay.addWidget(self.template_combo)
        top_lay.addWidget(btn_switch_tpl)
        top_lay.addWidget(btn_regen)
        top_lay.addWidget(btn_autofit_all)
        top_lay.addWidget(btn_preview)
        root.addWidget(top_card)

        # 3-Column Workspace Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 1. Left Column: Generated Labels Navigator
        left_card = QFrame()
        left_card.setMinimumWidth(250)
        left_card.setMaximumWidth(320)
        left_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(10, 10, 10, 10)
        left_lay.setSpacing(8)

        lbl_nav = QLabel("Generated Labels")
        lbl_nav.setStyleSheet("font-size: 10pt; font-weight: 600; color: #0F172A; border: none;")
        left_lay.addWidget(lbl_nav)

        self.label_search = QLineEdit()
        self.label_search.setPlaceholderText("Search labels...")
        self.label_search.textChanged.connect(self._refresh_labels_list)
        left_lay.addWidget(self.label_search)

        self.label_filter_combo = QComboBox()
        self.label_filter_combo.addItems(["All Labels", "Included Only", "Custom Edited", "Overflow / Missing"])
        self.label_filter_combo.currentIndexChanged.connect(self._refresh_labels_list)
        left_lay.addWidget(self.label_filter_combo)

        self.labels_list = QListWidget()
        self.labels_list.currentItemChanged.connect(self._on_label_list_changed)
        self.labels_list.itemChanged.connect(self._on_label_check_changed)
        left_lay.addWidget(self.labels_list, 1)

        nav_btns = QHBoxLayout()
        btn_add_blank = QPushButton("+ Add Label")
        btn_add_blank.clicked.connect(self._add_manual_label)
        btn_reset_lbl = QPushButton("Reset to Template")
        btn_reset_lbl.clicked.connect(self._reset_selected_label)
        nav_btns.addWidget(btn_add_blank)
        nav_btns.addWidget(btn_reset_lbl)
        left_lay.addLayout(nav_btns)
        splitter.addWidget(left_card)

        # 2. Center Column: Visual Label Canvas
        center_card = QFrame()
        center_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        center_lay = QVBoxLayout(center_card)
        center_lay.setContentsMargins(10, 10, 10, 10)
        center_lay.setSpacing(8)

        canvas_bar = QHBoxLayout()
        btn_add_field = QPushButton("+ Add Excel Field")
        btn_add_field.setProperty("class", "PrimaryButton")
        btn_add_field.clicked.connect(lambda: self._add_element("field"))

        btn_add_static = QPushButton("+ Add Static Text")
        btn_add_static.clicked.connect(lambda: self._add_element("static"))

        btn_remove_el = QPushButton("Remove Element")
        btn_remove_el.setProperty("class", "DangerButton")
        btn_remove_el.clicked.connect(self._remove_selected_element)

        btn_zoom_out = QPushButton("Zoom -")
        btn_zoom_out.clicked.connect(lambda: self.canvas.zoom_out())
        btn_zoom_in = QPushButton("Zoom +")
        btn_zoom_in.clicked.connect(lambda: self.canvas.zoom_in())
        btn_fit = QPushButton("Fit")
        btn_fit.clicked.connect(lambda: self.canvas.fit_label())

        canvas_bar.addWidget(btn_add_field)
        canvas_bar.addWidget(btn_add_static)
        canvas_bar.addWidget(btn_remove_el)
        canvas_bar.addStretch(1)
        canvas_bar.addWidget(btn_zoom_out)
        canvas_bar.addWidget(btn_zoom_in)
        canvas_bar.addWidget(btn_fit)
        center_lay.addLayout(canvas_bar)

        self.canvas = LabelDesignCanvas()
        self.canvas.elementSelected.connect(self._on_canvas_element_selected)
        self.canvas.elementGeometryChanged.connect(self._on_canvas_element_geometry_changed)
        self.canvas.elementTextEdited.connect(self._on_canvas_element_text_edited)
        center_lay.addWidget(self.canvas, 1)

        self.diag_status_label = QLabel("Tip: Drag elements to reposition, drag bottom-right corner to resize, or double-click text to edit directly.")
        self.diag_status_label.setStyleSheet("color: #475569; font-size: 8.5pt; border: none;")
        self.diag_status_label.setWordWrap(True)
        center_lay.addWidget(self.diag_status_label)
        splitter.addWidget(center_card)

        # 3. Right Column: Precision Element & Label Properties
        right_card = QFrame()
        right_card.setMinimumWidth(310)
        right_card.setMaximumWidth(380)
        right_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(10, 10, 10, 10)
        right_lay.setSpacing(8)

        lbl_prop = QLabel("Element & Label Properties")
        lbl_prop.setStyleSheet("font-size: 10pt; font-weight: 600; color: #0F172A; border: none;")
        right_lay.addWidget(lbl_prop)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        prop_body = QWidget()
        prop_lay = QVBoxLayout(prop_body)
        prop_lay.setSpacing(10)

        # Element selector list
        grp_elems = QGroupBox("Elements in Label")
        el_lay = QVBoxLayout(grp_elems)
        self.elements_combo = QComboBox()
        self.elements_combo.currentIndexChanged.connect(self._on_elements_combo_changed)
        el_lay.addWidget(self.elements_combo)
        prop_lay.addWidget(grp_elems)

        # Source & Content
        grp_src = QGroupBox("Content & Data Binding")
        f_src = QVBoxLayout(grp_src)

        src_mode_row = QHBoxLayout()
        self.radio_linked = QRadioButton("Linked Field")
        self.radio_pattern = QRadioButton("Multi-Field")
        self.radio_static = QRadioButton("Static Text")
        self.radio_linked.toggled.connect(self._on_source_type_toggled)
        self.radio_pattern.toggled.connect(self._on_source_type_toggled)
        src_mode_row.addWidget(self.radio_linked)
        src_mode_row.addWidget(self.radio_pattern)
        src_mode_row.addWidget(self.radio_static)
        f_src.addLayout(src_mode_row)

        self.field_combo = QComboBox()
        self.field_combo.currentTextChanged.connect(self._on_field_binding_changed)
        f_src.addWidget(self.field_combo)

        self.pattern_edit = QLineEdit()
        self.pattern_edit.setPlaceholderText("e.g. {Title} {Full Name} or {Designation}, {Organization}")
        self.pattern_edit.textChanged.connect(self._on_pattern_changed)
        f_src.addWidget(self.pattern_edit)

        lbl_txt = QLabel("Displayed / Static Text:")
        f_src.addWidget(lbl_txt)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setFixedHeight(68)
        self.text_edit.textChanged.connect(self._on_inspector_text_changed)
        f_src.addWidget(self.text_edit)
        prop_lay.addWidget(grp_src)

        # Exact Position & Size (mm)
        grp_geom = QGroupBox("Position & Size (mm)")
        f_geom = QFormLayout(grp_geom)
        self.spin_x = MmSpinBox(-20.0, 400.0, 0.25)
        self.spin_y = MmSpinBox(-20.0, 400.0, 0.25)
        self.spin_w = MmSpinBox(2.0, 400.0, 0.5)
        self.spin_h = MmSpinBox(2.0, 400.0, 0.5)
        for sp in (self.spin_x, self.spin_y, self.spin_w, self.spin_h):
            sp.valueChanged.connect(self._on_inspector_geometry_changed)

        row_xy = QHBoxLayout()
        row_xy.addWidget(QLabel("X:"))
        row_xy.addWidget(self.spin_x)
        row_xy.addWidget(QLabel("Y:"))
        row_xy.addWidget(self.spin_y)

        row_wh = QHBoxLayout()
        row_wh.addWidget(QLabel("W:"))
        row_wh.addWidget(self.spin_w)
        row_wh.addWidget(QLabel("H:"))
        row_wh.addWidget(self.spin_h)

        f_geom.addRow("Position:", row_xy)
        f_geom.addRow("Box Size:", row_wh)
        prop_lay.addWidget(grp_geom)

        # Typography & Formatting
        grp_typo = QGroupBox("Typography & Alignment")
        f_typo = QFormLayout(grp_typo)

        self.font_combo = QComboBox()
        self.font_combo.addItems(AVAILABLE_FONT_FAMILIES)
        self.font_combo.currentTextChanged.connect(self._on_inspector_style_changed)

        self.font_size_spin = QDoubleSpinBox()
        self.font_size_spin.setRange(4.0, 72.0)
        self.font_size_spin.setSingleStep(0.5)
        self.font_size_spin.setDecimals(1)
        self.font_size_spin.setSuffix(" pt")
        self.font_size_spin.valueChanged.connect(self._on_inspector_style_changed)

        style_row = QHBoxLayout()
        self.btn_bold = QPushButton("B")
        self.btn_bold.setCheckable(True)
        self.btn_bold.setFixedWidth(34)
        self.btn_bold.setStyleSheet("font-weight: 700;")
        self.btn_bold.setProperty("class", "ToggleButton")
        self.btn_bold.clicked.connect(self._on_inspector_style_changed)

        self.btn_italic = QPushButton("I")
        self.btn_italic.setCheckable(True)
        self.btn_italic.setFixedWidth(34)
        self.btn_italic.setStyleSheet("font-style: italic;")
        self.btn_italic.setProperty("class", "ToggleButton")
        self.btn_italic.clicked.connect(self._on_inspector_style_changed)

        self.align_combo = QComboBox()
        self.align_combo.addItems(["left", "center", "right"])
        self.align_combo.currentTextChanged.connect(self._on_inspector_style_changed)

        self.btn_color = QPushButton("Color")
        self.btn_color.clicked.connect(self._pick_element_color)

        style_row.addWidget(self.btn_bold)
        style_row.addWidget(self.btn_italic)
        style_row.addWidget(self.align_combo, 1)
        style_row.addWidget(self.btn_color)

        self.line_spacing_spin = QDoubleSpinBox()
        self.line_spacing_spin.setRange(0.8, 3.0)
        self.line_spacing_spin.setSingleStep(0.05)
        self.line_spacing_spin.setDecimals(2)
        self.line_spacing_spin.valueChanged.connect(self._on_inspector_style_changed)

        self.wrap_chk = QCheckBox("Wrap text within box")
        self.wrap_chk.toggled.connect(self._on_inspector_style_changed)

        f_typo.addRow("Font Family:", self.font_combo)
        f_typo.addRow("Font Size:", self.font_size_spin)
        f_typo.addRow("Format / Align:", style_row)
        f_typo.addRow("Line Spacing:", self.line_spacing_spin)
        f_typo.addRow("", self.wrap_chk)
        prop_lay.addWidget(grp_typo)

        # Label Internal Margins
        grp_pad = QGroupBox("Label Internal Margins (mm)")
        f_pad = QFormLayout(grp_pad)
        self.pad_top = MmSpinBox(0.0, 30.0, 0.5)
        self.pad_bot = MmSpinBox(0.0, 30.0, 0.5)
        self.pad_left = MmSpinBox(0.0, 30.0, 0.5)
        self.pad_right = MmSpinBox(0.0, 30.0, 0.5)
        for sp in (self.pad_top, self.pad_bot, self.pad_left, self.pad_right):
            sp.valueChanged.connect(self._on_label_padding_changed)

        p_tb = QHBoxLayout()
        p_tb.addWidget(QLabel("T:"))
        p_tb.addWidget(self.pad_top)
        p_tb.addWidget(QLabel("B:"))
        p_tb.addWidget(self.pad_bot)
        p_lr = QHBoxLayout()
        p_lr.addWidget(QLabel("L:"))
        p_lr.addWidget(self.pad_left)
        p_lr.addWidget(QLabel("R:"))
        p_lr.addWidget(self.pad_right)
        f_pad.addRow("Top / Bottom:", p_tb)
        f_pad.addRow("Left / Right:", p_lr)
        self.flow_vert_chk = QCheckBox("Auto-stack elements vertically")
        self.flow_vert_chk.toggled.connect(self._on_label_padding_changed)
        self.elem_gap_spin = MmSpinBox(0.0, 20.0, 0.25)
        self.elem_gap_spin.valueChanged.connect(self._on_label_padding_changed)
        f_pad.addRow("Flow:", self.flow_vert_chk)
        f_pad.addRow("Element Gap:", self.elem_gap_spin)
        prop_lay.addWidget(grp_pad)
        prop_lay.addStretch(1)

        scroll.setWidget(prop_body)
        right_lay.addWidget(scroll, 1)
        splitter.addWidget(right_card)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 1)
        root.addWidget(splitter, 1)

    def set_project(self, project: Project | None, select_label_id: str | None = None) -> None:
        self.project = project
        self._refresh_template_combo()
        if not project:
            self.labels_list.clear()
            self.canvas.load_label(
                template=self.db.list_templates()[0],
                elements=[],
            )
            return

        if select_label_id:
            self._selected_label_id = select_label_id
        elif project.labels and not any(l.label_id == self._selected_label_id for l in project.labels):
            self._selected_label_id = project.labels[0].label_id
        elif not project.labels:
            self._selected_label_id = None

        self._refresh_field_choices()
        self._refresh_labels_list()
        self._load_active_canvas_and_inspector()

    def _refresh_template_combo(self) -> None:
        self.template_combo.clear()
        for tpl in self.db.list_templates():
            self.template_combo.addItem(tpl.name, tpl.template_id)
        if self.project:
            idx = self.template_combo.findData(self.project.template_id)
            if idx >= 0:
                self.template_combo.setCurrentIndex(idx)

    def _refresh_field_choices(self) -> None:
        self.field_combo.blockSignals(True)
        self.field_combo.clear()
        fields = list(DEFAULT_MAPPING_FIELDS)
        if self.project:
            for cf in self.project.custom_fields:
                if cf not in fields:
                    fields.append(cf)
            for col in self.project.source_columns:
                if col not in fields:
                    fields.append(col)
        self.field_combo.addItems(fields)
        self.field_combo.blockSignals(False)

    def _set_editing_mode(self, global_mode: bool) -> None:
        self._global_mode = global_mode
        if global_mode:
            self.mode_hint_label.setText(
                "Global Mode: Edits apply to the project template and update all labels."
            )
        else:
            self.mode_hint_label.setText(
                "Individual Mode: Edits apply only to the currently selected label."
            )
        self._load_active_canvas_and_inspector()

    def _current_label(self) -> GeneratedLabel | None:
        if not self.project or not self._selected_label_id:
            return None
        for lbl in self.project.labels:
            if lbl.label_id == self._selected_label_id:
                return lbl
        return None

    def _active_elements_list(self) -> list[LabelElement]:
        if not self.project:
            return []
        if self._global_mode:
            return self.project.template.elements
        lbl = self._current_label()
        if lbl is not None:
            return lbl.elements
        return self.project.template.elements

    def _selected_element(self) -> LabelElement | None:
        elems = self._active_elements_list()
        if not elems:
            return None
        for el in elems:
            if el.element_id == self._selected_element_id:
                return el
        return elems[0]

    def _refresh_labels_list(self) -> None:
        if not self.project:
            return
        self._updating_list = True
        try:
            query = self.label_search.text().strip().lower()
            flt = self.label_filter_combo.currentText()
            self.labels_list.clear()

            selected_row = -1
            for lbl in sorted(self.project.labels, key=lambda l: l.position_index):
                summary = lbl.summary_text()
                diag = evaluate_label_diagnostics(lbl, self.project.template)
                if flt == "Included Only" and not lbl.included:
                    continue
                if flt == "Custom Edited" and not lbl.has_custom_override:
                    continue
                if flt == "Overflow / Missing" and not diag.has_issues:
                    continue
                if query and query not in summary.lower():
                    continue

                badges = []
                if lbl.has_custom_override:
                    badges.append("Edited")
                if diag.overflow_elements:
                    badges.append("Overflow")
                if diag.missing_fields:
                    badges.append("Missing")
                suffix = f" [{' | '.join(badges)}]" if badges else ""
                item_text = f"#{lbl.position_index + 1}: {summary}{suffix}"

                item = QListWidgetItem(item_text)
                item.setFlags(
                    item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable
                )
                item.setCheckState(Qt.CheckState.Checked if lbl.included else Qt.CheckState.Unchecked)
                item.setData(Qt.ItemDataRole.UserRole, lbl.label_id)
                self.labels_list.addItem(item)
                if lbl.label_id == self._selected_label_id:
                    selected_row = self.labels_list.count() - 1

            if selected_row >= 0:
                self.labels_list.setCurrentRow(selected_row)
            elif self.labels_list.count() > 0 and not self._selected_label_id:
                self.labels_list.setCurrentRow(0)
                self._selected_label_id = self.labels_list.item(0).data(Qt.ItemDataRole.UserRole)
        finally:
            self._updating_list = False

    def _on_label_list_changed(self, current: QListWidgetItem | None, _prev) -> None:
        if self._updating_list or not current:
            return
        self._selected_label_id = current.data(Qt.ItemDataRole.UserRole)
        self._load_active_canvas_and_inspector()

    def _on_label_check_changed(self, item: QListWidgetItem) -> None:
        if self._updating_list or not self.project:
            return
        lid = item.data(Qt.ItemDataRole.UserRole)
        for lbl in self.project.labels:
            if lbl.label_id == lid:
                lbl.included = item.checkState() == Qt.CheckState.Checked
                break
        self.db.save_project(self.project)
        self.projectUpdated.emit()

    def _load_active_canvas_and_inspector(self) -> None:
        if not self.project:
            return
        elems = self._active_elements_list()
        if elems and not any(e.element_id == self._selected_element_id for e in elems):
            self._selected_element_id = elems[0].element_id
        elif not elems:
            self._selected_element_id = None

        self.canvas.load_label(
            self.project.template,
            elems,
            selected_element_id=self._selected_element_id,
            global_mode=self._global_mode,
        )
        self._populate_inspector()
        self._update_diag_banner()

    def _populate_inspector(self) -> None:
        if not self.project:
            return
        self._loading_inspector = True
        try:
            tpl = self.project.template
            self.pad_top.setValue(tpl.padding_top_mm)
            self.pad_bot.setValue(tpl.padding_bottom_mm)
            self.pad_left.setValue(tpl.padding_left_mm)
            self.pad_right.setValue(tpl.padding_right_mm)
            self.flow_vert_chk.setChecked(tpl.flow_vertically)
            self.elem_gap_spin.setValue(tpl.element_gap_mm)

            elems = self._active_elements_list()
            self.elements_combo.clear()
            sel_idx = -1
            for idx, el in enumerate(elems):
                if el.source_type == "field":
                    tag = f"[{el.field_name}]"
                elif el.source_type == "pattern":
                    tag = f"[{el.pattern_text or 'Pattern'}]"
                else:
                    tag = "[Static]"
                self.elements_combo.addItem(f"{el.name} {tag}", el.element_id)
                if el.element_id == self._selected_element_id:
                    sel_idx = idx
            if sel_idx >= 0:
                self.elements_combo.setCurrentIndex(sel_idx)

            el = self._selected_element()
            has_el = el is not None
            for w in (
                self.radio_linked,
                self.radio_pattern,
                self.radio_static,
                self.field_combo,
                self.pattern_edit,
                self.text_edit,
                self.spin_x,
                self.spin_y,
                self.spin_w,
                self.spin_h,
                self.font_combo,
                self.font_size_spin,
                self.btn_bold,
                self.btn_italic,
                self.align_combo,
                self.line_spacing_spin,
                self.wrap_chk,
                self.btn_color,
            ):
                w.setEnabled(has_el)

            if not el:
                self.text_edit.clear()
                self.pattern_edit.clear()
                return

            self.radio_linked.setChecked(el.source_type == "field")
            self.radio_pattern.setChecked(el.source_type == "pattern")
            self.radio_static.setChecked(el.source_type == "static")
            self.field_combo.setVisible(el.source_type == "field")
            self.field_combo.setEnabled(el.source_type == "field")
            self.pattern_edit.setVisible(el.source_type == "pattern")
            self.pattern_edit.setEnabled(el.source_type == "pattern")
            self.pattern_edit.setText(el.pattern_text)
            if el.field_name:
                if self.field_combo.findText(el.field_name) < 0:
                    self.field_combo.addItem(el.field_name)
                self.field_combo.setCurrentText(el.field_name)

            if self._global_mode:
                if el.source_type == "static":
                    display_txt = el.static_text
                elif el.source_type == "pattern":
                    display_txt = el.pattern_text
                else:
                    display_txt = f"[{el.field_name}]"
                self.text_edit.setEnabled(el.source_type == "static")
            else:
                display_txt = el.text_value
                self.text_edit.setEnabled(True)
            self.text_edit.setPlainText(display_txt)

            self.spin_x.setValue(el.x_mm)
            self.spin_y.setValue(el.y_mm)
            self.spin_w.setValue(el.width_mm)
            self.spin_h.setValue(el.height_mm)

            if self.font_combo.findText(el.font_family) < 0:
                self.font_combo.addItem(el.font_family)
            self.font_combo.setCurrentText(el.font_family)
            self.font_size_spin.setValue(el.font_size_pt)
            self.btn_bold.setChecked(el.bold)
            self.btn_italic.setChecked(el.italic)
            self.align_combo.setCurrentText(el.alignment)
            self.line_spacing_spin.setValue(el.line_spacing)
            self.wrap_chk.setChecked(el.wrap_text)
        finally:
            self._loading_inspector = False

    def _update_diag_banner(self) -> None:
        if not self.project or self._global_mode:
            self.diag_status_label.setText(
                "Global Template Mode: Geometry, fonts, and bindings sync to all labels."
            )
            self.diag_status_label.setStyleSheet("color: #1E40AF; font-size: 8.5pt; border: none;")
            return

        lbl = self._current_label()
        if not lbl:
            self.diag_status_label.setText("No labels generated yet. Import contacts or click '+ Add Label'.")
            return
        diag = evaluate_label_diagnostics(lbl, self.project.template)
        parts = []
        if diag.overflow_elements:
            parts.append(f"Overflow detected in: {', '.join(diag.overflow_elements)}")
        if diag.missing_fields:
            parts.append(f"Blank linked fields: {', '.join(diag.missing_fields)}")
        if parts:
            self.diag_status_label.setText(" | ".join(parts))
            self.diag_status_label.setStyleSheet("color: #B45309; font-weight: 600; font-size: 8.5pt; border: none;")
        else:
            self.diag_status_label.setText(
                f"Label #{lbl.position_index + 1} OK  ({self.project.template.page_settings.label_width_mm:.1f} x "
                f"{self.project.template.page_settings.label_height_mm:.1f} mm)"
            )
            self.diag_status_label.setStyleSheet("color: #166534; font-size: 8.5pt; border: none;")

    def _persist_after_edit(self, sync_global: bool = False) -> None:
        if not self.project:
            return
        if sync_global:
            sync_template_to_labels(self.project, preserve_custom_overrides=True)
        elif not self._global_mode:
            lbl = self._current_label()
            if lbl:
                lbl.has_custom_override = True
        self.db.save_project(self.project)
        self._refresh_labels_list()
        self.projectUpdated.emit()

    def _on_elements_combo_changed(self, idx: int) -> None:
        if self._loading_inspector or idx < 0:
            return
        eid = self.elements_combo.currentData()
        if eid:
            self._selected_element_id = eid
            self.canvas.select_element(eid)
            self._populate_inspector()

    def _on_canvas_element_selected(self, element_id: str) -> None:
        self._selected_element_id = element_id
        self._populate_inspector()

    def _on_canvas_element_geometry_changed(
        self, element_id: str, x_mm: float, y_mm: float, w_mm: float, h_mm: float
    ) -> None:
        if not self.project:
            return
        self._selected_element_id = element_id
        el = self._selected_element()
        if not el:
            return
        el.x_mm = x_mm
        el.y_mm = y_mm
        el.width_mm = w_mm
        el.height_mm = h_mm
        if not self._global_mode:
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self._populate_inspector()
        self._update_diag_banner()

    def _on_canvas_element_text_edited(self, element_id: str, new_text: str) -> None:
        if not self.project:
            return
        self._selected_element_id = element_id
        el = self._selected_element()
        if not el:
            return
        if self._global_mode:
            el.source_type = "static"
            el.static_text = new_text
        else:
            el.text_value = new_text
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self._load_active_canvas_and_inspector()

    def _on_source_type_toggled(self) -> None:
        if self._loading_inspector or not self.project:
            return
        el = self._selected_element()
        if not el:
            return
        if self.radio_linked.isChecked():
            el.source_type = "field"
        elif self.radio_pattern.isChecked():
            el.source_type = "pattern"
            if not el.pattern_text:
                el.pattern_text = f"{{{el.field_name or 'Full Name'}}}"
        else:
            el.source_type = "static"
        if not self._global_mode:
            lbl = self._current_label()
            contact = next(
                (c for c in self.project.contacts if lbl and c.record_id == lbl.contact_id),
                None,
            )
            el.text_value = resolve_element_text(el, contact)
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self._load_active_canvas_and_inspector()

    def _on_pattern_changed(self, pattern_text: str) -> None:
        if self._loading_inspector or not self.project:
            return
        el = self._selected_element()
        if not el or el.source_type != "pattern":
            return
        el.pattern_text = pattern_text
        if not self._global_mode:
            lbl = self._current_label()
            contact = next(
                (c for c in self.project.contacts if lbl and c.record_id == lbl.contact_id),
                None,
            )
            el.text_value = resolve_element_text(el, contact)
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self.canvas.load_label(
            self.project.template,
            self._active_elements_list(),
            selected_element_id=el.element_id,
            global_mode=self._global_mode,
        )
        self._update_diag_banner()

    def _on_field_binding_changed(self, field_name: str) -> None:
        if self._loading_inspector or not self.project or not field_name:
            return
        el = self._selected_element()
        if not el or el.source_type != "field":
            return
        el.field_name = field_name
        el.name = field_name
        if not self._global_mode:
            lbl = self._current_label()
            contact = next(
                (c for c in self.project.contacts if lbl and c.record_id == lbl.contact_id),
                None,
            )
            el.text_value = resolve_element_text(el, contact)
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self._load_active_canvas_and_inspector()

    def _on_inspector_text_changed(self) -> None:
        if self._loading_inspector or not self.project:
            return
        el = self._selected_element()
        if not el:
            return
        txt = self.text_edit.toPlainText()
        if self._global_mode:
            if el.source_type == "static":
                el.static_text = txt
        else:
            el.text_value = txt
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self.canvas.load_label(
            self.project.template,
            self._active_elements_list(),
            selected_element_id=el.element_id,
            global_mode=self._global_mode,
        )
        self._update_diag_banner()

    def _on_inspector_geometry_changed(self) -> None:
        if self._loading_inspector or not self.project:
            return
        el = self._selected_element()
        if not el:
            return
        el.x_mm = self.spin_x.value()
        el.y_mm = self.spin_y.value()
        el.width_mm = self.spin_w.value()
        el.height_mm = self.spin_h.value()
        if not self._global_mode:
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self.canvas.load_label(
            self.project.template,
            self._active_elements_list(),
            selected_element_id=el.element_id,
            global_mode=self._global_mode,
        )
        self._update_diag_banner()

    def _on_inspector_style_changed(self) -> None:
        if self._loading_inspector or not self.project:
            return
        el = self._selected_element()
        if not el:
            return
        el.font_family = self.font_combo.currentText()
        el.font_size_pt = self.font_size_spin.value()
        el.bold = self.btn_bold.isChecked()
        el.italic = self.btn_italic.isChecked()
        el.alignment = self.align_combo.currentText()
        el.line_spacing = self.line_spacing_spin.value()
        el.wrap_text = self.wrap_chk.isChecked()
        if not self._global_mode:
            el.is_custom_override = True
        self._persist_after_edit(sync_global=self._global_mode)
        self.canvas.load_label(
            self.project.template,
            self._active_elements_list(),
            selected_element_id=el.element_id,
            global_mode=self._global_mode,
        )
        self._update_diag_banner()

    def _pick_element_color(self) -> None:
        if not self.project:
            return
        el = self._selected_element()
        if not el:
            return
        chosen = QColorDialog.getColor(parent=self, title="Select Text Color")
        if chosen.isValid():
            el.color_hex = chosen.name()
            if not self._global_mode:
                el.is_custom_override = True
            self._persist_after_edit(sync_global=self._global_mode)
            self._load_active_canvas_and_inspector()

    def _on_label_padding_changed(self) -> None:
        if self._loading_inspector or not self.project:
            return
        tpl = self.project.template
        tpl.padding_top_mm = self.pad_top.value()
        tpl.padding_bottom_mm = self.pad_bot.value()
        tpl.padding_left_mm = self.pad_left.value()
        tpl.padding_right_mm = self.pad_right.value()
        tpl.flow_vertically = self.flow_vert_chk.isChecked()
        tpl.element_gap_mm = self.elem_gap_spin.value()
        self.db.save_project(self.project)
        self.canvas.load_label(
            tpl,
            self._active_elements_list(),
            selected_element_id=self._selected_element_id,
            global_mode=self._global_mode,
        )

    def _add_element(self, source_type: str) -> None:
        if not self.project:
            return
        pl, pt, pw, _ph = self.project.template.content_bounds_mm()
        elems = self._active_elements_list()
        next_y = round(pt + min(22.0, len(elems) * 4.5), 2)
        new_el = LabelElement(
            element_id=new_id("el"),
            name="Phone" if source_type == "field" else "Note",
            source_type=source_type,
            field_name="Phone" if source_type == "field" else "",
            static_text="CONFIDENTIAL" if source_type == "static" else "",
            text_value="",
            x_mm=round(pl, 2),
            y_mm=next_y,
            width_mm=round(min(pw, 60.0), 2),
            height_mm=5.0,
            font_family="Helvetica",
            font_size_pt=9.0,
        )
        if not self._global_mode:
            lbl = self._current_label()
            if not lbl:
                return
            contact = next((c for c in self.project.contacts if c.record_id == lbl.contact_id), None)
            new_el.text_value = resolve_element_text(new_el, contact)
            new_el.is_custom_override = True
            lbl.elements.append(new_el)
            lbl.has_custom_override = True
        else:
            self.project.template.elements.append(new_el)

        self._selected_element_id = new_el.element_id
        self._persist_after_edit(sync_global=self._global_mode)
        self._load_active_canvas_and_inspector()

    def _remove_selected_element(self) -> None:
        if not self.project:
            return
        el = self._selected_element()
        if not el:
            return
        elems = self._active_elements_list()
        elems[:] = [e for e in elems if e.element_id != el.element_id]
        self._selected_element_id = elems[0].element_id if elems else None
        self._persist_after_edit(sync_global=self._global_mode)
        self._load_active_canvas_and_inspector()

    def _add_manual_label(self) -> None:
        if not self.project:
            return
        lbl = build_label_from_template(
            project_id=self.project.project_id,
            template=self.project.template,
            contact=None,
            position_index=len(self.project.labels),
        )
        lbl.has_custom_override = True
        if lbl.elements:
            lbl.elements[0].text_value = "Recipient Name"
        self.project.labels.append(lbl)
        self._selected_label_id = lbl.label_id
        self.db.save_project(self.project)
        self._refresh_labels_list()
        self._load_active_canvas_and_inspector()
        self.projectUpdated.emit()

    def _reset_selected_label(self) -> None:
        if not self.project:
            return
        lbl = self._current_label()
        if not lbl:
            return
        contact = next((c for c in self.project.contacts if c.record_id == lbl.contact_id), None)
        reset_label_to_template(lbl, self.project.template, contact)
        self.db.save_project(self.project)
        self._refresh_labels_list()
        self._load_active_canvas_and_inspector()
        self.projectUpdated.emit()

    def _apply_selected_template_to_project(self) -> None:
        if not self.project:
            return
        tid = self.template_combo.currentData()
        if not tid:
            return
        tpl = self.db.get_template(tid)
        if not tpl:
            return
        self.project.template_id = tpl.template_id
        self.project.template = tpl.clone(new_name=tpl.name, new_id_flag=False)
        sync_template_to_labels(self.project, preserve_custom_overrides=True)
        self.db.save_project(self.project)
        self._refresh_labels_list()
        self._load_active_canvas_and_inspector()
        self.projectUpdated.emit()

    def _regenerate_labels(self) -> None:
        if not self.project:
            return
        if not self.project.contacts:
            QMessageBox.information(
                self, "No Contacts", "Import contacts in the Excel Import tab first."
            )
            return
        reply = QMessageBox.question(
            self,
            "Regenerate Labels",
            "Regenerate labels from selected Excel contacts using the current template?\n"
            "Individually customized labels will be preserved.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        generate_labels_for_project(
            self.project,
            only_selected_contacts=True,
            auto_fit_long_text=False,
            preserve_custom_labels=True,
        )
        recompute_label_positions(self.project.labels)
        if self.project.labels:
            self._selected_label_id = self.project.labels[0].label_id
        self.db.save_project(self.project)
        self._refresh_labels_list()
        self._load_active_canvas_and_inspector()
        self.projectUpdated.emit()

    def _auto_fit_all_labels(self) -> None:
        if not self.project or not self.project.labels:
            return
        adjusted_labels = 0
        for lbl in self.project.labels:
            if auto_fit_label_elements(lbl) > 0:
                lbl.has_custom_override = True
                adjusted_labels += 1
        self.db.save_project(self.project)
        self._refresh_labels_list()
        self._load_active_canvas_and_inspector()
        self.projectUpdated.emit()
        QMessageBox.information(
            self,
            "Auto-Fit Complete",
            f"Adjusted font sizing on {adjusted_labels} label(s) to prevent text cutoff.",
        )
