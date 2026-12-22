"""Live Preview, Diagnostics, PDF Export, and Direct Printing page (Modules G & H)."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.constants import ORIENTATIONS, PAGE_SIZES_MM
from src.models.project import GeneratedLabel, Project
from src.services.label_generator import auto_fit_label_elements
from src.services.layout_engine import evaluate_label_diagnostics
from src.services.pdf_exporter import (
    PdfExportOptions,
    effective_export_page_settings,
    export_labels_to_pdf,
)
from src.services.print_service import open_native_print_preview, print_labels_with_dialog
from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon
from src.ui.widgets.label_canvas import PagePreviewCanvas
from src.ui.widgets.numeric_mm_spin import MmSpinBox


class PreviewAndExportPage(QWidget):
    """Live print-accurate preview, overflow/missing diagnostics, PDF export, and printing."""

    editLabelInEditorRequested = Signal(str)
    projectUpdated = Signal()

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.project: Project | None = None
        self._current_page = 0
        self._selected_label_id: str | None = None
        self._single_label_mode = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Top Preview Controls Bar
        top_card = QFrame()
        top_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        top_lay = QHBoxLayout(top_card)
        top_lay.setContentsMargins(12, 8, 12, 8)
        top_lay.setSpacing(8)

        self.view_mode_combo = QComboBox()
        self.view_mode_combo.addItems(["Complete Page View", "Individual Label View"])
        self.view_mode_combo.currentIndexChanged.connect(self._on_view_mode_changed)

        self.btn_prev_page = QPushButton("< Previous")
        self.btn_prev_page.clicked.connect(self._prev_page)
        self.page_status_label = QLabel("Page 1 of 1")
        self.page_status_label.setStyleSheet("font-weight: 600; border: none; min-width: 90px;")
        self.page_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_next_page = QPushButton("Next >")
        self.btn_next_page.clicked.connect(self._next_page)

        btn_zoom_out = QPushButton("Zoom -")
        btn_zoom_out.clicked.connect(lambda: self.preview_canvas.zoom_out())
        btn_zoom_in = QPushButton("Zoom +")
        btn_zoom_in.clicked.connect(lambda: self.preview_canvas.zoom_in())
        btn_fit = QPushButton("Fit View")
        btn_fit.clicked.connect(lambda: self.preview_canvas.fit_page())

        self.highlight_diag_chk = QCheckBox("Highlight Overflow && Missing Fields")
        self.highlight_diag_chk.setChecked(True)
        self.highlight_diag_chk.toggled.connect(self._refresh_canvas)

        top_lay.addWidget(QLabel("Preview:"))
        top_lay.addWidget(self.view_mode_combo)
        top_lay.addSpacing(8)
        top_lay.addWidget(self.btn_prev_page)
        top_lay.addWidget(self.page_status_label)
        top_lay.addWidget(self.btn_next_page)
        top_lay.addSpacing(8)
        top_lay.addWidget(btn_zoom_out)
        top_lay.addWidget(btn_zoom_in)
        top_lay.addWidget(btn_fit)
        top_lay.addStretch(1)
        top_lay.addWidget(self.highlight_diag_chk)
        root.addWidget(top_card)

        # Main Splitter: Left = Live Canvas, Right = Diagnostics + Export/Print Settings
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Preview Canvas
        canvas_card = QFrame()
        canvas_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        canvas_lay = QVBoxLayout(canvas_card)
        canvas_lay.setContentsMargins(10, 10, 10, 10)
        canvas_lay.setSpacing(6)

        self.preview_canvas = PagePreviewCanvas()
        self.preview_canvas.labelClicked.connect(self._on_canvas_label_clicked)
        canvas_lay.addWidget(self.preview_canvas, 1)

        self.canvas_footer = QLabel("Click any label on the sheet to inspect or export individually.")
        self.canvas_footer.setStyleSheet("color: #475569; font-size: 8.5pt; border: none;")
        canvas_lay.addWidget(self.canvas_footer)
        splitter.addWidget(canvas_card)

        # Right: Diagnostics & Export Panel
        right_card = QFrame()
        right_card.setMinimumWidth(340)
        right_card.setMaximumWidth(420)
        right_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        right_outer = QVBoxLayout(right_card)
        right_outer.setContentsMargins(10, 10, 10, 10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        panel_lay = QVBoxLayout(panel)
        panel_lay.setSpacing(10)

        # Diagnostics Group
        grp_diag = QGroupBox("Pre-Print Verification & Diagnostics")
        diag_lay = QVBoxLayout(grp_diag)
        self.diag_summary_label = QLabel("No issues detected.")
        self.diag_summary_label.setWordWrap(True)
        diag_lay.addWidget(self.diag_summary_label)

        self.diag_list = QListWidget()
        self.diag_list.setMaximumHeight(120)
        self.diag_list.itemClicked.connect(self._on_diag_item_clicked)
        diag_lay.addWidget(self.diag_list)

        diag_btns = QHBoxLayout()
        btn_edit_sel = QPushButton("Edit Selected Label")
        btn_edit_sel.clicked.connect(self._open_selected_in_editor)
        btn_autofit = QPushButton("Auto-Fit Overflow")
        btn_autofit.clicked.connect(self._auto_fit_overflowing)
        diag_btns.addWidget(btn_edit_sel)
        diag_btns.addWidget(btn_autofit)
        diag_lay.addLayout(diag_btns)
        panel_lay.addWidget(grp_diag)

        # Scope Group
        grp_scope = QGroupBox("Export & Print Scope")
        scope_lay = QVBoxLayout(grp_scope)
        self.radio_all = QRadioButton("All Included Labels")
        self.radio_selected = QRadioButton("Selected Labels (checked below)")
        self.radio_individual = QRadioButton("Single Individual Label")
        self.radio_all.setChecked(True)
        for rb in (self.radio_all, self.radio_selected, self.radio_individual):
            rb.toggled.connect(self._update_scope_controls)
            scope_lay.addWidget(rb)

        self.selected_labels_list = QListWidget()
        self.selected_labels_list.setMaximumHeight(120)
        self.selected_labels_list.setVisible(False)
        scope_lay.addWidget(self.selected_labels_list)

        slot_row = QHBoxLayout()
        slot_row.addWidget(QLabel("Start Slot on Sheet 1:"))
        self.start_slot_spin = QSpinBox()
        self.start_slot_spin.setRange(1, 200)
        self.start_slot_spin.setValue(1)
        slot_row.addWidget(self.start_slot_spin)
        scope_lay.addLayout(slot_row)
        panel_lay.addWidget(grp_scope)

        # Paper & Scaling Group
        grp_paper = QGroupBox("Paper Size, Orientation & Scaling")
        f_paper = QFormLayout(grp_paper)

        self.paper_combo = QComboBox()
        self.paper_combo.addItem("Template Default", "")
        for p_name in PAGE_SIZES_MM:
            self.paper_combo.addItem(p_name, p_name)
        self.paper_combo.currentIndexChanged.connect(self._on_paper_override_changed)

        self.custom_w_spin = MmSpinBox(20.0, 1000.0, 1.0)
        self.custom_h_spin = MmSpinBox(20.0, 1000.0, 1.0)
        self.custom_w_spin.setValue(210.0)
        self.custom_h_spin.setValue(297.0)
        self.custom_w_spin.setEnabled(False)
        self.custom_h_spin.setEnabled(False)
        self.custom_w_spin.valueChanged.connect(self._refresh_canvas)
        self.custom_h_spin.valueChanged.connect(self._refresh_canvas)

        c_row = QHBoxLayout()
        c_row.addWidget(QLabel("W:"))
        c_row.addWidget(self.custom_w_spin)
        c_row.addWidget(QLabel("H:"))
        c_row.addWidget(self.custom_h_spin)

        self.orient_combo = QComboBox()
        self.orient_combo.addItem("Template Default", "")
        for o in ORIENTATIONS:
            self.orient_combo.addItem(o, o)
        self.orient_combo.currentIndexChanged.connect(self._refresh_canvas)

        self.enable_scale_chk = QCheckBox("Override 100% scale (user permission)")
        self.enable_scale_chk.setChecked(False)
        self.enable_scale_chk.toggled.connect(self._on_scale_toggle)

        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(25.0, 200.0)
        self.scale_spin.setSingleStep(1.0)
        self.scale_spin.setDecimals(1)
        self.scale_spin.setValue(100.0)
        self.scale_spin.setSuffix(" %")
        self.scale_spin.setEnabled(False)

        self.cut_guides_chk = QCheckBox("Include label border cut guides")
        self.cut_guides_chk.setChecked(False)

        self.autofit_export_chk = QCheckBox("Auto-fit overflowing text on export")
        self.autofit_export_chk.setChecked(False)

        f_paper.addRow("Paper Size:", self.paper_combo)
        f_paper.addRow("Custom Size:", c_row)
        f_paper.addRow("Orientation:", self.orient_combo)
        f_paper.addRow("", self.enable_scale_chk)
        f_paper.addRow("Print Scale:", self.scale_spin)
        f_paper.addRow("", self.cut_guides_chk)
        f_paper.addRow("", self.autofit_export_chk)
        panel_lay.addWidget(grp_paper)

        # Primary Export / Print Actions
        btn_pdf = QPushButton(" Export Print-Ready PDF...")
        btn_pdf.setProperty("class", "PrimaryButton")
        btn_pdf.setMinimumHeight(36)
        btn_pdf.setIcon(get_ui_icon("pdf", "#FFFFFF"))
        btn_pdf.clicked.connect(self._export_pdf)

        btn_print = QPushButton(" Print Directly...")
        btn_print.setMinimumHeight(34)
        btn_print.setIcon(get_ui_icon("print", "#1D4ED8"))
        btn_print.setToolTip(
            "Opens the Windows Print dialog. (Note: Windows 11 shows 'This app doesn't support print preview' for desktop apps—use the Live Preview here or 'System Print Preview...' before clicking Print.)"
        )
        btn_print.clicked.connect(self._print_direct)

        btn_sys_preview = QPushButton("System Print Preview && Print...")
        btn_sys_preview.setMinimumHeight(32)
        btn_sys_preview.clicked.connect(self._open_system_print_preview)

        panel_lay.addWidget(btn_pdf)
        panel_lay.addWidget(btn_print)
        panel_lay.addWidget(btn_sys_preview)
        panel_lay.addStretch(1)

        scroll.setWidget(panel)
        right_outer.addWidget(scroll, 1)
        splitter.addWidget(right_card)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

    def set_project(self, project: Project | None) -> None:
        self.project = project
        self._current_page = 0
        if project and project.labels:
            active = project.active_labels()
            if active and not any(l.label_id == self._selected_label_id for l in active):
                self._selected_label_id = active[0].label_id
        else:
            self._selected_label_id = None

        self._populate_selected_labels_list()
        self._run_diagnostics()
        self._refresh_canvas()

    def _populate_selected_labels_list(self) -> None:
        self.selected_labels_list.clear()
        if not self.project:
            return
        for lbl in self.project.active_labels():
            item = QListWidgetItem(f"#{lbl.position_index + 1}: {lbl.summary_text()}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, lbl.label_id)
            self.selected_labels_list.addItem(item)

    def _run_diagnostics(self) -> None:
        self.diag_list.clear()
        if not self.project:
            self.diag_summary_label.setText("No active project.")
            return
        active = self.project.active_labels()
        overflow_cnt = 0
        missing_cnt = 0
        for lbl in active:
            diag = evaluate_label_diagnostics(lbl, self.project.template)
            if diag.overflow_elements:
                overflow_cnt += 1
            if diag.missing_fields:
                missing_cnt += 1
            if diag.has_issues:
                msgs = []
                if diag.overflow_elements:
                    msgs.append("Overflow: " + ", ".join(diag.overflow_elements))
                if diag.missing_fields:
                    msgs.append("Missing: " + ", ".join(diag.missing_fields))
                item = QListWidgetItem(f"Label #{lbl.position_index + 1} - {'; '.join(msgs)}")
                item.setData(Qt.ItemDataRole.UserRole, lbl.label_id)
                self.diag_list.addItem(item)

        if overflow_cnt == 0 and missing_cnt == 0:
            self.diag_summary_label.setText(
                f"Verified {len(active)} label(s): No text overflow or missing mapped fields."
            )
            self.diag_summary_label.setStyleSheet("color: #166534; font-weight: 600;")
        else:
            self.diag_summary_label.setText(
                f"Checked {len(active)} label(s): {overflow_cnt} with text overflow, "
                f"{missing_cnt} with blank fields."
            )
            self.diag_summary_label.setStyleSheet("color: #B45309; font-weight: 600;")

    def _current_options(self) -> PdfExportOptions:
        scope = "all"
        selected_ids: set[str] | None = None
        if self.radio_selected.isChecked():
            scope = "selected"
            selected_ids = set()
            for i in range(self.selected_labels_list.count()):
                it = self.selected_labels_list.item(i)
                if it.checkState() == Qt.CheckState.Checked:
                    selected_ids.add(it.data(Qt.ItemDataRole.UserRole))
        elif self.radio_individual.isChecked():
            scope = "individual"

        paper = self.paper_combo.currentData() or None
        orient = self.orient_combo.currentData() or None
        scale = self.scale_spin.value() if self.enable_scale_chk.isChecked() else 100.0

        return PdfExportOptions(
            scope=scope,
            selected_label_ids=selected_ids,
            individual_label_id=self._selected_label_id,
            start_slot_index=max(0, self.start_slot_spin.value() - 1),
            override_page_size_name=paper,
            override_orientation=orient,
            override_custom_width_mm=self.custom_w_spin.value() if paper == "Custom" else None,
            override_custom_height_mm=self.custom_h_spin.value() if paper == "Custom" else None,
            scale_percent=scale,
            draw_cut_guides=self.cut_guides_chk.isChecked(),
            auto_fit_overflow=self.autofit_export_chk.isChecked(),
            document_title=self.project.name if self.project else "Address Labels",
        )

    def _refresh_canvas(self) -> None:
        if not self.project:
            return
        opts = self._current_options()
        eff_ps = effective_export_page_settings(self.project.template, opts)
        eff_tpl = self.project.template.clone(new_name=self.project.template.name, new_id_flag=False)
        eff_tpl.page_settings = eff_ps

        active = self.project.active_labels()
        per_page = eff_ps.labels_per_page()
        self.start_slot_spin.setMaximum(max(1, per_page))

        if self._single_label_mode:
            target = next((l for l in active if l.label_id == self._selected_label_id), None)
            if target is None and active:
                target = active[0]
                self._selected_label_id = target.label_id
            idx = active.index(target) if target in active else 0
            self.page_status_label.setText(f"Label {idx + 1} of {max(1, len(active))}")
            self.btn_prev_page.setEnabled(idx > 0)
            self.btn_next_page.setEnabled(idx + 1 < len(active))
            self.preview_canvas.render_page(
                eff_tpl,
                [],
                auto_fit=self.autofit_export_chk.isChecked(),
                highlight_issues=self.highlight_diag_chk.isChecked(),
                selected_label_id=self._selected_label_id,
                single_label=target,
            )
            return

        total_pages = max(1, math.ceil(max(1, len(active)) / per_page))
        self._current_page = max(0, min(total_pages - 1, self._current_page))
        self.page_status_label.setText(f"Page {self._current_page + 1} of {total_pages}")
        self.btn_prev_page.setEnabled(self._current_page > 0)
        self.btn_next_page.setEnabled(self._current_page + 1 < total_pages)

        start = self._current_page * per_page
        page_slice: list[GeneratedLabel | None] = list(active[start : start + per_page])
        while len(page_slice) < per_page:
            page_slice.append(None)

        self.preview_canvas.render_page(
            eff_tpl,
            page_slice,
            auto_fit=self.autofit_export_chk.isChecked(),
            highlight_issues=self.highlight_diag_chk.isChecked(),
            selected_label_id=self._selected_label_id,
            single_label=None,
        )

    def _on_view_mode_changed(self, idx: int) -> None:
        self._single_label_mode = idx == 1
        self._refresh_canvas()

    def _prev_page(self) -> None:
        if not self.project:
            return
        if self._single_label_mode:
            active = self.project.active_labels()
            for i, lbl in enumerate(active):
                if lbl.label_id == self._selected_label_id and i > 0:
                    self._selected_label_id = active[i - 1].label_id
                    break
        else:
            self._current_page = max(0, self._current_page - 1)
        self._refresh_canvas()

    def _next_page(self) -> None:
        if not self.project:
            return
        if self._single_label_mode:
            active = self.project.active_labels()
            for i, lbl in enumerate(active):
                if lbl.label_id == self._selected_label_id and i + 1 < len(active):
                    self._selected_label_id = active[i + 1].label_id
                    break
        else:
            self._current_page += 1
        self._refresh_canvas()

    def _on_canvas_label_clicked(self, label_id: str) -> None:
        self._selected_label_id = label_id
        if self.project:
            lbl = next((l for l in self.project.active_labels() if l.label_id == label_id), None)
            if lbl:
                self.canvas_footer.setText(
                    f"Selected Label #{lbl.position_index + 1}: {lbl.summary_text()}"
                )
        self._refresh_canvas()

    def _on_diag_item_clicked(self, item: QListWidgetItem) -> None:
        if not self.project:
            return
        lid = item.data(Qt.ItemDataRole.UserRole)
        self._selected_label_id = lid
        active = self.project.active_labels()
        per_page = self.project.template.page_settings.labels_per_page()
        for i, lbl in enumerate(active):
            if lbl.label_id == lid:
                self._current_page = i // per_page
                break
        self._refresh_canvas()

    def _open_selected_in_editor(self) -> None:
        if self._selected_label_id:
            self.editLabelInEditorRequested.emit(self._selected_label_id)

    def _auto_fit_overflowing(self) -> None:
        if not self.project:
            return
        fixed = 0
        for lbl in self.project.active_labels():
            if auto_fit_label_elements(lbl) > 0:
                lbl.has_custom_override = True
                fixed += 1
        self.db.save_project(self.project)
        self._run_diagnostics()
        self._refresh_canvas()
        self.projectUpdated.emit()
        QMessageBox.information(
            self, "Auto-Fit Complete", f"Adjusted font size on {fixed} overflowing label(s)."
        )

    def _update_scope_controls(self) -> None:
        self.selected_labels_list.setVisible(self.radio_selected.isChecked())

    def _on_paper_override_changed(self) -> None:
        is_custom = self.paper_combo.currentData() == "Custom"
        self.custom_w_spin.setEnabled(is_custom)
        self.custom_h_spin.setEnabled(is_custom)
        self._refresh_canvas()

    def _on_scale_toggle(self, checked: bool) -> None:
        self.scale_spin.setEnabled(checked)
        if not checked:
            self.scale_spin.setValue(100.0)

    def _export_pdf(self) -> None:
        if not self.project:
            return
        opts = self._current_options()
        if opts.scope == "individual" and not opts.individual_label_id:
            QMessageBox.information(
                self, "Select Label", "Click a label on the preview sheet first to export it individually."
            )
            return

        default_name = f"{self.project.name.replace(' ', '_')}_Labels.pdf"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Print-Ready PDF",
            default_name,
            "PDF Document (*.pdf)",
        )
        if not out_path:
            return
        try:
            pages = export_labels_to_pdf(
                out_path,
                self.project.template,
                self.project.labels,
                options=opts,
            )
            QMessageBox.information(
                self,
                "PDF Exported",
                f"Exported {pages} page(s) at {opts.scale_percent:.1f}% scale to:\n{out_path}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _print_direct(self) -> None:
        if not self.project:
            return
        opts = self._current_options()
        if opts.scope == "individual" and not opts.individual_label_id:
            QMessageBox.information(
                self, "Select Label", "Click a label on the preview sheet first to print it individually."
            )
            return
        try:
            pages = print_labels_with_dialog(
                self,
                self.project.template,
                self.project.labels,
                options=opts,
            )
            if pages is not None:
                QMessageBox.information(
                    self, "Print Sent", f"Sent {pages} label sheet page(s) to the printer."
                )
        except Exception as exc:
            QMessageBox.critical(self, "Print Error", str(exc))

    def _open_system_print_preview(self) -> None:
        if not self.project:
            return
        opts = self._current_options()
        if opts.scope == "individual" and not opts.individual_label_id:
            QMessageBox.information(
                self, "Select Label", "Click a label on the preview sheet first to preview it individually."
            )
            return
        try:
            open_native_print_preview(
                self,
                self.project.template,
                self.project.labels,
                options=opts,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Print Preview Error", str(exc))
