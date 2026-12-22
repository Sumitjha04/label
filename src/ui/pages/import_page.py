"""Excel / CSV Import, Data Editing, Duplicate Detection, and Column Mapping page (Modules B & C)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.constants import DEFAULT_MAPPING_FIELDS
from src.models.project import ColumnMappingProfile, ContactRecord, Project
from src.services.excel_importer import (
    apply_mappings_to_contacts,
    detect_duplicates,
    list_worksheets,
    load_spreadsheet,
    suggest_column_mappings,
)
from src.services.label_generator import generate_labels_for_project, sync_template_to_labels
from src.services.pdf_exporter import PdfExportOptions, export_labels_to_pdf
from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon


class ImportAndMappingPage(QWidget):
    """Import XLSX/XLS/CSV, edit contact table, detect duplicates, and map columns."""

    projectUpdated = Signal()
    proceedToEditorRequested = Signal()
    proceedToPreviewRequested = Signal()
    ensureProjectRequested = Signal(str)

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.project: Project | None = None
        self._populating_table = False
        self._mapping_combos: dict[str, QComboBox] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # File & Worksheet Bar
        top_card = QFrame()
        top_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        top_lay = QHBoxLayout(top_card)
        top_lay.setContentsMargins(12, 10, 12, 10)
        top_lay.setSpacing(8)

        self.file_path_edit = QLineEdit()
        self.file_path_edit.setReadOnly(True)
        self.file_path_edit.setPlaceholderText("Select an Excel (.xlsx, .xls) or CSV (.csv) spreadsheet...")

        btn_browse = QPushButton(" Browse File...")
        btn_browse.setIcon(get_ui_icon("import", "#1D4ED8"))
        btn_browse.clicked.connect(self.browse_spreadsheet)

        lbl_sheet = QLabel("Worksheet:")
        lbl_sheet.setStyleSheet("border: none; font-weight: 600;")
        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(180)
        self.sheet_combo.currentTextChanged.connect(self._on_sheet_combo_changed)

        lbl_hdr_row = QLabel("Header Row:")
        lbl_hdr_row.setStyleSheet("border: none; font-weight: 600;")
        self.header_row_spin = QSpinBox()
        self.header_row_spin.setRange(0, 50)
        self.header_row_spin.setSpecialValueText("Auto")
        self.header_row_spin.setValue(0)
        self.header_row_spin.setToolTip("Auto-detect header row (0), or specify exact 1-based Excel row number.")

        btn_load_sheet = QPushButton("Reload Sheet")
        btn_load_sheet.setProperty("class", "PrimaryButton")
        btn_load_sheet.clicked.connect(self._load_selected_sheet)

        top_lay.addWidget(self.file_path_edit, 1)
        top_lay.addWidget(btn_browse)
        top_lay.addWidget(lbl_sheet)
        top_lay.addWidget(self.sheet_combo)
        top_lay.addWidget(lbl_hdr_row)
        top_lay.addWidget(self.header_row_spin)
        top_lay.addWidget(btn_load_sheet)
        root.addWidget(top_card)

        # Main Horizontal Splitter: Left = Data Table, Right = Column Mapping
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel: Contacts Table & Duplicate Tools
        left_card = QFrame()
        left_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(12, 12, 12, 12)
        left_lay.setSpacing(8)

        filter_bar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filter contacts (name, address, phone, email)...")
        self.search_edit.textChanged.connect(self._refresh_table_visibility)

        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All Records", "Selected Only", "Duplicates Only"])
        self.filter_combo.currentIndexChanged.connect(self._refresh_table_visibility)

        btn_sel_all = QPushButton("Select All")
        btn_sel_all.clicked.connect(lambda: self._set_all_selected(True))
        btn_desel_all = QPushButton("Clear Selection")
        btn_desel_all.clicked.connect(lambda: self._set_all_selected(False))
        btn_dedup = QPushButton("Uncheck Duplicates")
        btn_dedup.clicked.connect(self._uncheck_duplicate_copies)
        btn_add_row = QPushButton("+ Add Row")
        btn_add_row.clicked.connect(self._add_manual_contact_row)

        filter_bar.addWidget(self.search_edit, 1)
        filter_bar.addWidget(self.filter_combo)
        filter_bar.addWidget(btn_sel_all)
        filter_bar.addWidget(btn_desel_all)
        filter_bar.addWidget(btn_dedup)
        filter_bar.addWidget(btn_add_row)
        left_lay.addLayout(filter_bar)

        self.summary_label = QLabel("No spreadsheet loaded.")
        self.summary_label.setStyleSheet("color: #475569; font-size: 8.5pt; border: none;")
        left_lay.addWidget(self.summary_label)

        self.data_table = QTableWidget(0, 0)
        self.data_table.setAlternatingRowColors(True)
        self.data_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.data_table.verticalHeader().setDefaultSectionSize(28)
        self.data_table.itemChanged.connect(self._on_table_item_changed)
        left_lay.addWidget(self.data_table, 1)

        splitter.addWidget(left_card)

        # Right Panel: Column Mapping & Profiles
        right_card = QFrame()
        right_card.setMinimumWidth(340)
        right_card.setMaximumWidth(440)
        right_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(12, 12, 12, 12)
        right_lay.setSpacing(10)

        hdr_map = QLabel("Column Mapping Configuration")
        hdr_map.setStyleSheet("font-size: 10.5pt; font-weight: 600; color: #0F172A; border: none;")
        right_lay.addWidget(hdr_map)

        # Saved profiles toolbar
        prof_row = QHBoxLayout()
        self.profile_combo = QComboBox()
        btn_load_prof = QPushButton("Load")
        btn_load_prof.clicked.connect(self._load_selected_profile)
        btn_save_prof = QPushButton("Save Profile")
        btn_save_prof.clicked.connect(self._save_mapping_profile)
        btn_del_prof = QPushButton("Del")
        btn_del_prof.clicked.connect(self._delete_selected_profile)
        prof_row.addWidget(self.profile_combo, 1)
        prof_row.addWidget(btn_load_prof)
        prof_row.addWidget(btn_save_prof)
        prof_row.addWidget(btn_del_prof)
        right_lay.addLayout(prof_row)

        map_tools = QHBoxLayout()
        btn_auto = QPushButton("Auto-Map Columns")
        btn_auto.clicked.connect(self._auto_map_columns)
        btn_add_field = QPushButton("+ Custom Field")
        btn_add_field.clicked.connect(self._add_custom_field)
        map_tools.addWidget(btn_auto)
        map_tools.addWidget(btn_add_field)
        right_lay.addLayout(map_tools)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background-color: #FFFFFF; border: none; }")
        self.mapping_container = QWidget()
        self.mapping_container.setStyleSheet("background-color: #FFFFFF; color: #1E293B;")
        self.mapping_form = QFormLayout(self.mapping_container)
        self.mapping_form.setContentsMargins(6, 6, 6, 6)
        self.mapping_form.setSpacing(8)
        scroll.setWidget(self.mapping_container)
        right_lay.addWidget(scroll, 1)

        self.auto_fit_gen_chk = QCheckBox("Auto-fit long names && addresses during generation")
        self.auto_fit_gen_chk.setChecked(True)
        right_lay.addWidget(self.auto_fit_gen_chk)

        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("Label Layout:"))
        self.template_combo = QComboBox()
        self.template_combo.currentIndexChanged.connect(self._on_template_changed)
        tpl_row.addWidget(self.template_combo, 1)
        right_lay.addLayout(tpl_row)

        btn_export_pdf = QPushButton(" Generate && Export Label PDF...")
        btn_export_pdf.setProperty("class", "PrimaryButton")
        btn_export_pdf.setMinimumHeight(36)
        btn_export_pdf.setIcon(get_ui_icon("pdf", "#FFFFFF"))
        btn_export_pdf.clicked.connect(self.generate_and_export_pdf)
        right_lay.addWidget(btn_export_pdf)

        nav_btns = QHBoxLayout()
        btn_generate = QPushButton("Edit Labels ->")
        btn_generate.setMinimumHeight(32)
        btn_generate.clicked.connect(self.apply_and_generate)

        btn_preview = QPushButton("Preview && Print ->")
        btn_preview.setMinimumHeight(32)
        btn_preview.clicked.connect(self.apply_and_preview)
        nav_btns.addWidget(btn_generate)
        nav_btns.addWidget(btn_preview)
        right_lay.addLayout(nav_btns)

        splitter.addWidget(right_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        self._refresh_profile_combo()

    def set_project(self, project: Project | None) -> None:
        self.project = project
        self._refresh_profile_combo()
        self._refresh_template_combo()
        if not project:
            self.file_path_edit.clear()
            self.sheet_combo.clear()
            self.data_table.setRowCount(0)
            self.data_table.setColumnCount(0)
            self.summary_label.setText("No spreadsheet loaded yet. Click 'Browse File...' to upload Excel or CSV.")
            self._rebuild_mapping_form()
            return

        self.file_path_edit.setText(project.source_file_path)
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        if project.source_file_path:
            try:
                sheets = list_worksheets(project.source_file_path)
                self.sheet_combo.addItems(sheets)
                if project.source_sheet_name in sheets:
                    self.sheet_combo.setCurrentText(project.source_sheet_name)
            except Exception:
                if project.source_sheet_name:
                    self.sheet_combo.addItem(project.source_sheet_name)
        elif project.source_sheet_name:
            self.sheet_combo.addItem(project.source_sheet_name)
        self.sheet_combo.blockSignals(False)

        self._populate_contacts_table()
        self._rebuild_mapping_form()

    def browse_spreadsheet(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Excel or CSV File",
            "",
            "Spreadsheets (*.xlsx *.xlsm *.xls *.csv);;Excel Workbook (*.xlsx *.xlsm);;Excel 97-2003 (*.xls);;CSV Files (*.csv)",
        )
        if not path:
            return
        if not self.project:
            from pathlib import Path
            self.ensureProjectRequested.emit(Path(path).stem)
        if not self.project:
            return
        try:
            sheets = list_worksheets(path)
        except Exception as exc:
            QMessageBox.critical(self, "Invalid File", str(exc))
            return

        self.file_path_edit.setText(path)
        self.header_row_spin.setValue(0)
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        self.sheet_combo.addItems(sheets)
        self.sheet_combo.blockSignals(False)

        # Pick the best contact-data worksheet (skipping Dashboard/Summary/Cover tabs when better tabs exist)
        target_sheet = sheets[0]
        if len(sheets) > 1:
            non_data_names = {"dashboard", "summary", "overview", "cover", "index", "readme", "stats", "charts"}
            best_score = -1.0
            for candidate in sheets:
                try:
                    cand_res = load_spreadsheet(path, sheet_name=candidate, header_row=None)
                    if not cand_res.contacts:
                        continue
                    mapped_hits = len(suggest_column_mappings(cand_res.columns))
                    score = mapped_hits * 10.0 + min(len(cand_res.contacts), 100) * 0.05
                    if candidate.strip().lower() in non_data_names:
                        score -= 50.0
                    if score > best_score:
                        best_score = score
                        target_sheet = candidate
                except Exception:
                    continue

        self.sheet_combo.blockSignals(True)
        self.sheet_combo.setCurrentText(target_sheet)
        self.sheet_combo.blockSignals(False)
        self._load_file_and_sheet(path, target_sheet)

    def _on_sheet_combo_changed(self, sheet_name: str) -> None:
        path = self.file_path_edit.text().strip() or (
            self.project.source_file_path if self.project else ""
        )
        if path and sheet_name:
            self._load_file_and_sheet(path, sheet_name)

    def _load_selected_sheet(self) -> None:
        path = self.file_path_edit.text().strip()
        if not path:
            QMessageBox.information(self, "No File Selected", "Please browse for an Excel or CSV file first.")
            return
        sheet = self.sheet_combo.currentText()
        self._load_file_and_sheet(path, sheet)

    def _load_file_and_sheet(self, path: str, sheet: str) -> None:
        if not self.project:
            return
        hdr_val = self.header_row_spin.value() if hasattr(self, "header_row_spin") else 0
        header_row = hdr_val if hdr_val > 0 else None
        try:
            result = load_spreadsheet(path, sheet_name=sheet, header_row=header_row)
        except Exception as exc:
            QMessageBox.critical(self, "Import Error", str(exc))
            return

        if not self.project.source_file_path and self.project.name.startswith("Label Project"):
            from pathlib import Path
            self.project.name = self.db.unique_project_name(Path(path).stem)

        self.file_path_edit.setText(result.file_path)
        self.project.source_file_path = result.file_path
        self.project.source_sheet_name = result.sheet_name
        self.project.source_columns = result.columns
        self.project.contacts = result.contacts

        # Suggest mappings for the active worksheet's columns
        suggested = suggest_column_mappings(result.columns, self.project.custom_fields)
        for k, v in self.project.column_mappings.items():
            if v in result.columns and k not in suggested:
                suggested[k] = v
        self.project.column_mappings = suggested

        apply_mappings_to_contacts(self.project.contacts, self.project.column_mappings)
        detect_duplicates(self.project.contacts, self.project.column_mappings)
        generate_labels_for_project(
            self.project,
            only_selected_contacts=True,
            auto_fit_long_text=self.auto_fit_gen_chk.isChecked(),
            preserve_custom_labels=False,
        )
        self.db.save_project(self.project)

        self._populate_contacts_table()
        self._rebuild_mapping_form()
        if not result.contacts:
            self.summary_label.setText(
                f"Worksheet '{result.sheet_name}' has no data rows. "
                f"Select another sheet from the Worksheet dropdown ({len(result.available_sheets)} sheets available)."
            )
        else:
            self.summary_label.setText(
                f"Sheet: '{result.sheet_name}' ({len(result.available_sheets)} sheet(s) in workbook, "
                f"Header Row {result.detected_header_row})  |  Records: {len(result.contacts)}  |  "
                f"Duplicates: {result.duplicate_count}"
            )
        self.projectUpdated.emit()

    def _populate_contacts_table(self) -> None:
        if not self.project:
            return
        self._populating_table = True
        try:
            cols = self.project.source_columns
            headers = ["Include", "Row", "Status", "Phones / Emails"] + cols
            self.data_table.clear()
            self.data_table.setColumnCount(len(headers))
            self.data_table.setHorizontalHeaderLabels(headers)
            self.data_table.setRowCount(len(self.project.contacts))

            dup_count = sum(1 for c in self.project.contacts if c.is_duplicate)
            selected_count = sum(1 for c in self.project.contacts if c.selected)
            self.summary_label.setText(
                f"Records: {len(self.project.contacts)}  |  Selected: {selected_count}  |  "
                f"Potential Duplicates Flagged: {dup_count}  (Double-click any cell to edit)"
            )

            for row_idx, rec in enumerate(self.project.contacts):
                chk_item = QTableWidgetItem()
                chk_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                chk_item.setCheckState(Qt.CheckState.Checked if rec.selected else Qt.CheckState.Unchecked)
                chk_item.setData(Qt.ItemDataRole.UserRole, rec.record_id)
                self.data_table.setItem(row_idx, 0, chk_item)

                row_num_item = QTableWidgetItem(str(rec.row_index + 1))
                row_num_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                row_num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.data_table.setItem(row_idx, 1, row_num_item)

                status_text = rec.duplicate_group if rec.is_duplicate else "OK"
                status_item = QTableWidgetItem(status_text)
                status_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if rec.is_duplicate:
                    status_item.setBackground(QColor("#FEF3C7"))
                    status_item.setForeground(QColor("#92400E"))
                self.data_table.setItem(row_idx, 2, status_item)

                contact_info = []
                if rec.phones:
                    contact_info.append("Tel: " + "; ".join(rec.phones))
                if rec.emails:
                    contact_info.append("Mail: " + "; ".join(rec.emails))
                pe_item = QTableWidgetItem(" | ".join(contact_info))
                pe_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.data_table.setItem(row_idx, 3, pe_item)

                for c_idx, col_name in enumerate(cols):
                    val = rec.raw_data.get(col_name, "")
                    cell_item = QTableWidgetItem(val)
                    cell_item.setData(Qt.ItemDataRole.UserRole, col_name)
                    if rec.is_duplicate:
                        cell_item.setBackground(QColor("#FFFBEB"))
                    self.data_table.setItem(row_idx, 4 + c_idx, cell_item)

            self.data_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            self.data_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
            self.data_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        finally:
            self._populating_table = False
        self._refresh_table_visibility()

    def _refresh_table_visibility(self) -> None:
        if not self.project:
            return
        query = self.search_edit.text().strip().lower()
        mode = self.filter_combo.currentText()
        for row_idx, rec in enumerate(self.project.contacts):
            show = True
            if mode == "Selected Only" and not rec.selected:
                show = False
            elif mode == "Duplicates Only" and not rec.is_duplicate:
                show = False
            if show and query and query not in rec.search_blob():
                show = False
            self.data_table.setRowHidden(row_idx, not show)

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        if self._populating_table or not self.project:
            return
        row = item.row()
        col = item.column()
        if row < 0 or row >= len(self.project.contacts):
            return
        rec = self.project.contacts[row]
        if col == 0:
            rec.selected = item.checkState() == Qt.CheckState.Checked
            sel_cnt = sum(1 for c in self.project.contacts if c.selected)
            dup_cnt = sum(1 for c in self.project.contacts if c.is_duplicate)
            self.summary_label.setText(
                f"Records: {len(self.project.contacts)}  |  Selected: {sel_cnt}  |  "
                f"Potential Duplicates Flagged: {dup_cnt}  (Double-click any cell to edit)"
            )
            self.db.save_project(self.project)
            self.projectUpdated.emit()
            return

        if col >= 4:
            col_name = item.data(Qt.ItemDataRole.UserRole)
            if col_name:
                rec.raw_data[col_name] = item.text().strip()
                apply_mappings_to_contacts([rec], self.project.column_mappings)
                detect_duplicates(self.project.contacts, self.project.column_mappings)
                self.db.save_project(self.project)
                self.projectUpdated.emit()

    def _set_all_selected(self, selected: bool) -> None:
        if not self.project:
            return
        for row_idx, rec in enumerate(self.project.contacts):
            if not self.data_table.isRowHidden(row_idx):
                rec.selected = selected
        self.db.save_project(self.project)
        self._populate_contacts_table()
        self.projectUpdated.emit()

    def _uncheck_duplicate_copies(self) -> None:
        if not self.project:
            return
        seen_groups: set[str] = set()
        unchecked = 0
        for rec in self.project.contacts:
            if rec.is_duplicate and rec.duplicate_group:
                if rec.duplicate_group in seen_groups:
                    if rec.selected:
                        rec.selected = False
                        unchecked += 1
                else:
                    seen_groups.add(rec.duplicate_group)
        self.db.save_project(self.project)
        self._populate_contacts_table()
        self.projectUpdated.emit()
        QMessageBox.information(
            self,
            "Duplicates Excluded",
            f"Unchecked {unchecked} duplicate record(s), keeping the first record in each group.",
        )

    def _add_manual_contact_row(self) -> None:
        if not self.project:
            return
        if not self.project.source_columns:
            self.project.source_columns = list(DEFAULT_MAPPING_FIELDS)
            self.project.column_mappings = {f: f for f in DEFAULT_MAPPING_FIELDS}
        new_rec = ContactRecord(
            row_index=len(self.project.contacts),
            raw_data={c: "" for c in self.project.source_columns},
            selected=True,
        )
        self.project.contacts.append(new_rec)
        apply_mappings_to_contacts([new_rec], self.project.column_mappings)
        self.db.save_project(self.project)
        self._populate_contacts_table()
        self._rebuild_mapping_form()
        self.projectUpdated.emit()

    def _all_target_fields(self) -> list[str]:
        fields = list(DEFAULT_MAPPING_FIELDS)
        if self.project:
            for cf in self.project.custom_fields:
                if cf not in fields:
                    fields.append(cf)
        return fields

    def _rebuild_mapping_form(self) -> None:
        while self.mapping_form.rowCount() > 0:
            self.mapping_form.removeRow(0)
        self._mapping_combos.clear()
        if not self.project:
            return

        source_choices = ["(Unmapped)"] + list(self.project.source_columns)
        for field_name in self._all_target_fields():
            combo = QComboBox()
            combo.addItems(source_choices)
            mapped_col = self.project.column_mappings.get(field_name, "")
            if mapped_col and mapped_col in self.project.source_columns:
                combo.setCurrentText(mapped_col)
            else:
                combo.setCurrentIndex(0)
            combo.currentTextChanged.connect(
                lambda text, f=field_name: self._on_mapping_changed(f, text)
            )
            self._mapping_combos[field_name] = combo

            if field_name in self.project.custom_fields:
                row_w = QWidget()
                row_l = QHBoxLayout(row_w)
                row_l.setContentsMargins(0, 0, 0, 0)
                row_l.setSpacing(4)
                row_l.addWidget(combo, 1)
                btn_rm = QPushButton("x")
                btn_rm.setFixedWidth(24)
                btn_rm.setToolTip(f"Remove custom field '{field_name}'")
                btn_rm.clicked.connect(lambda _=False, f=field_name: self._remove_custom_field(f))
                row_l.addWidget(btn_rm)
                self.mapping_form.addRow(QLabel(f"{field_name} *:"), row_w)
            else:
                self.mapping_form.addRow(QLabel(f"{field_name}:"), combo)

    def _on_mapping_changed(self, field_name: str, selected_col: str) -> None:
        if not self.project:
            return
        if selected_col == "(Unmapped)":
            self.project.column_mappings.pop(field_name, None)
        else:
            self.project.column_mappings[field_name] = selected_col
        apply_mappings_to_contacts(self.project.contacts, self.project.column_mappings)
        detect_duplicates(self.project.contacts, self.project.column_mappings)
        self.db.save_project(self.project)

    def _auto_map_columns(self) -> None:
        if not self.project or not self.project.source_columns:
            return
        self.project.column_mappings = suggest_column_mappings(
            self.project.source_columns, self.project.custom_fields
        )
        apply_mappings_to_contacts(self.project.contacts, self.project.column_mappings)
        detect_duplicates(self.project.contacts, self.project.column_mappings)
        self.db.save_project(self.project)
        self._rebuild_mapping_form()
        self._populate_contacts_table()

    def _add_custom_field(self) -> None:
        if not self.project:
            return
        name, ok = QInputDialog.getText(
            self, "Add Custom Label Field", "Enter custom field name (e.g., Department, Membership ID):"
        )
        if not ok or not name.strip():
            return
        cleaned = " ".join(name.strip().split())
        if cleaned in self._all_target_fields():
            QMessageBox.information(self, "Field Exists", f"Field '{cleaned}' already exists.")
            return
        self.project.custom_fields.append(cleaned)
        # Auto-match if a column has the same name
        for col in self.project.source_columns:
            if col.lower() == cleaned.lower():
                self.project.column_mappings[cleaned] = col
                break
        self.db.save_project(self.project)
        self._rebuild_mapping_form()

    def _remove_custom_field(self, field_name: str) -> None:
        if not self.project:
            return
        if field_name in self.project.custom_fields:
            self.project.custom_fields.remove(field_name)
        self.project.column_mappings.pop(field_name, None)
        self.db.save_project(self.project)
        self._rebuild_mapping_form()

    def _refresh_profile_combo(self) -> None:
        self.profile_combo.clear()
        self.profile_combo.addItem("(Select Saved Mapping Profile)", "")
        for prof in self.db.list_mapping_profiles():
            self.profile_combo.addItem(prof.name, prof.profile_id)

    def _save_mapping_profile(self) -> None:
        if not self.project:
            return
        name, ok = QInputDialog.getText(
            self, "Save Mapping Profile", "Profile name:"
        )
        if not ok or not name.strip():
            return
        profile = ColumnMappingProfile(
            name=name.strip(),
            mappings=dict(self.project.column_mappings),
            custom_fields=list(self.project.custom_fields),
        )
        self.db.save_mapping_profile(profile)
        self._refresh_profile_combo()
        idx = self.profile_combo.findText(profile.name)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        QMessageBox.information(self, "Profile Saved", f"Mapping profile '{profile.name}' saved.")

    def _load_selected_profile(self) -> None:
        if not self.project:
            return
        pid = self.profile_combo.currentData()
        if not pid:
            return
        profiles = {p.profile_id: p for p in self.db.list_mapping_profiles()}
        prof = profiles.get(pid)
        if not prof:
            return
        for cf in prof.custom_fields:
            if cf not in self.project.custom_fields and cf not in DEFAULT_MAPPING_FIELDS:
                self.project.custom_fields.append(cf)
        valid_mappings = {
            k: v for k, v in prof.mappings.items() if v in self.project.source_columns
        }
        self.project.column_mappings = valid_mappings
        apply_mappings_to_contacts(self.project.contacts, self.project.column_mappings)
        detect_duplicates(self.project.contacts, self.project.column_mappings)
        self.db.save_project(self.project)
        self._rebuild_mapping_form()
        self._populate_contacts_table()

    def _delete_selected_profile(self) -> None:
        pid = self.profile_combo.currentData()
        if not pid:
            return
        if QMessageBox.question(
            self, "Delete Profile", "Delete the selected column mapping profile?"
        ) == QMessageBox.StandardButton.Yes:
            self.db.delete_mapping_profile(pid)
            self._refresh_profile_combo()

    def _refresh_template_combo(self) -> None:
        if not hasattr(self, "template_combo"):
            return
        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        for tpl in self.db.list_templates():
            self.template_combo.addItem(tpl.name, tpl.template_id)
        if self.project:
            idx = self.template_combo.findData(self.project.template_id)
            if idx >= 0:
                self.template_combo.setCurrentIndex(idx)
        self.template_combo.blockSignals(False)

    def _on_template_changed(self) -> None:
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
        if self.project.labels:
            sync_template_to_labels(self.project, preserve_custom_overrides=True)
        self.db.save_project(self.project)
        self.projectUpdated.emit()

    def _prepare_generated_labels(self) -> bool:
        if not self.project:
            return False
        if not self.project.contacts:
            QMessageBox.warning(
                self, "No Contacts", "Please upload an Excel/CSV file or add a contact row first."
            )
            return False
        apply_mappings_to_contacts(self.project.contacts, self.project.column_mappings)
        detect_duplicates(self.project.contacts, self.project.column_mappings)

        selected = [c for c in self.project.contacts if c.selected]
        if not selected:
            QMessageBox.warning(
                self, "No Records Selected", "Select at least one contact record to generate labels."
            )
            return False

        generate_labels_for_project(
            self.project,
            only_selected_contacts=True,
            auto_fit_long_text=self.auto_fit_gen_chk.isChecked(),
            preserve_custom_labels=True,
        )
        self.db.save_project(self.project)
        self.projectUpdated.emit()
        return True

    def generate_and_export_pdf(self) -> None:
        if not self._prepare_generated_labels() or not self.project:
            return
        default_name = f"{self.project.name.replace(' ', '_')}_Labels.pdf"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Label PDF",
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
                PdfExportOptions(
                    scope="all",
                    auto_fit_overflow=self.auto_fit_gen_chk.isChecked(),
                    document_title=self.project.name,
                ),
            )
            QMessageBox.information(
                self,
                "Label PDF Generated",
                f"Generated {len(self.project.active_labels())} label(s) across {pages} PDF page(s):\n{out_path}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "PDF Export Failed", str(exc))

    def apply_and_preview(self) -> None:
        if not self._prepare_generated_labels():
            return
        self.proceedToPreviewRequested.emit()

    def apply_and_generate(self) -> None:
        if not self._prepare_generated_labels() or not self.project:
            return
        QMessageBox.information(
            self,
            "Labels Generated",
            f"Generated {len(self.project.labels)} label(s) from selected contact records.",
        )
        self.proceedToEditorRequested.emit()
