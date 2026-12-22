"""Dashboard workspace page (Module A)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon
from src.ui.widgets.metric_card import MetricCard


class DashboardPage(QWidget):
    """Executive overview with KPIs, quick actions, recent projects, and saved templates."""

    newProjectRequested = Signal()
    importExcelRequested = Signal()
    quickExportPdfRequested = Signal()
    openProjectRequested = Signal(str)
    duplicateProjectRequested = Signal(str)
    openTemplateDesignerRequested = Signal(str)
    createProjectFromTemplateRequested = Signal(str)
    backupRequested = Signal()

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(16)

        # Quick Actions Bar
        actions_card = QFrame()
        actions_card.setProperty("class", "Card")
        actions_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        actions_layout = QHBoxLayout(actions_card)
        actions_layout.setContentsMargins(16, 12, 16, 12)
        actions_layout.setSpacing(10)

        intro_box = QVBoxLayout()
        intro_box.setSpacing(2)
        lbl_welcome = QLabel("Label Operations Workspace")
        lbl_welcome.setStyleSheet("font-size: 11.5pt; font-weight: 700; color: #0F172A; border: none;")
        lbl_sub = QLabel(
            "Create address label projects from Excel/CSV spreadsheets, customize layouts in millimetres, and export print-ready PDFs offline."
        )
        lbl_sub.setStyleSheet("color: #64748B; font-size: 8.5pt; border: none;")
        intro_box.addWidget(lbl_welcome)
        intro_box.addWidget(lbl_sub)
        actions_layout.addLayout(intro_box, 1)

        btn_import = QPushButton(" Upload Excel && Generate")
        btn_import.setProperty("class", "PrimaryButton")
        btn_import.setIcon(get_ui_icon("import", "#FFFFFF"))
        btn_import.clicked.connect(self.importExcelRequested.emit)

        btn_export = QPushButton(" Export Label PDF")
        btn_export.setIcon(get_ui_icon("pdf", "#1D4ED8"))
        btn_export.clicked.connect(self.quickExportPdfRequested.emit)

        btn_new = QPushButton(" New Project")
        btn_new.setIcon(get_ui_icon("plus", "#334155"))
        btn_new.clicked.connect(self.newProjectRequested.emit)

        btn_backup = QPushButton(" Backup Data")
        btn_backup.setIcon(get_ui_icon("backup", "#334155"))
        btn_backup.clicked.connect(self.backupRequested.emit)

        actions_layout.addWidget(btn_import)
        actions_layout.addWidget(btn_export)
        actions_layout.addWidget(btn_new)
        actions_layout.addWidget(btn_backup)
        root.addWidget(actions_card)

        # KPI Cards Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.card_projects = MetricCard("Total Projects", "0", "Stored locally in SQLite")
        self.card_labels = MetricCard("Total Labels Generated", "0", "Active labels across all projects")
        self.card_templates = MetricCard("Saved Templates", "0", "Built-in & custom label sheets")
        self.card_profiles = MetricCard("Mapping Profiles", "0", "Reusable column mapping presets")
        for c in (self.card_projects, self.card_labels, self.card_templates, self.card_profiles):
            kpi_row.addWidget(c, 1)
        root.addLayout(kpi_row)

        # Main Two-Column Content: Recent Projects + Saved Templates
        split = QHBoxLayout()
        split.setSpacing(14)

        # Left: Recently Opened Projects
        proj_card = QFrame()
        proj_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        proj_layout = QVBoxLayout(proj_card)
        proj_layout.setContentsMargins(14, 14, 14, 14)
        proj_layout.setSpacing(10)

        proj_hdr = QLabel("Recently Opened Projects")
        proj_hdr.setStyleSheet("font-size: 10.5pt; font-weight: 600; color: #0F172A; border: none;")
        proj_layout.addWidget(proj_hdr)

        self.recent_table = QTableWidget(0, 5)
        self.recent_table.setHorizontalHeaderLabels(
            ["Project Name", "Source File", "Labels", "Last Opened", "Actions"]
        )
        self.recent_table.setAlternatingRowColors(True)
        self.recent_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.recent_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.recent_table.verticalHeader().setVisible(False)
        hdr = self.recent_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        proj_layout.addWidget(self.recent_table, 1)

        split.addWidget(proj_card, 3)

        # Right: Saved Templates
        tpl_card = QFrame()
        tpl_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        tpl_layout = QVBoxLayout(tpl_card)
        tpl_layout.setContentsMargins(14, 14, 14, 14)
        tpl_layout.setSpacing(10)

        tpl_hdr = QLabel("Saved Label Templates")
        tpl_hdr.setStyleSheet("font-size: 10.5pt; font-weight: 600; color: #0F172A; border: none;")
        tpl_layout.addWidget(tpl_hdr)

        self.templates_list = QListWidget()
        self.templates_list.itemDoubleClicked.connect(self._on_template_double_click)
        tpl_layout.addWidget(self.templates_list, 1)

        tpl_btns = QHBoxLayout()
        btn_use_tpl = QPushButton("New Project With Template")
        btn_use_tpl.setProperty("class", "PrimaryButton")
        btn_use_tpl.clicked.connect(self._on_use_selected_template)
        btn_edit_tpl = QPushButton("Edit in Designer")
        btn_edit_tpl.clicked.connect(self._on_edit_selected_template)
        tpl_btns.addWidget(btn_use_tpl)
        tpl_btns.addWidget(btn_edit_tpl)
        tpl_layout.addLayout(tpl_btns)

        split.addWidget(tpl_card, 2)
        root.addLayout(split, 1)

    def refresh(self) -> None:
        """Reload dashboard metrics, recent projects, and templates from SQLite."""
        stats = self.db.get_dashboard_stats()
        self.card_projects.set_value(str(stats["total_projects"]))
        self.card_labels.set_value(str(stats["total_labels"]))
        self.card_templates.set_value(str(stats["total_templates"]))
        self.card_profiles.set_value(str(stats["total_mapping_profiles"]))

        projects = self.db.list_projects(limit=12)
        self.recent_table.setRowCount(0)
        for row_idx, proj in enumerate(projects):
            self.recent_table.insertRow(row_idx)
            self.recent_table.setItem(row_idx, 0, QTableWidgetItem(proj["name"]))
            src = proj["source_file_path"] or "No spreadsheet linked"
            if "/" in src or "\\" in src:
                src_short = src.replace("\\", "/").split("/")[-1]
            else:
                src_short = src
            self.recent_table.setItem(row_idx, 1, QTableWidgetItem(src_short))
            lbl_item = QTableWidgetItem(str(proj["label_count"]))
            lbl_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.recent_table.setItem(row_idx, 2, lbl_item)
            opened = (proj["last_opened_at"] or "")[:16].replace("T", " ")
            self.recent_table.setItem(row_idx, 3, QTableWidgetItem(opened))

            btn_widget = QWidget()
            btn_lay = QHBoxLayout(btn_widget)
            btn_lay.setContentsMargins(4, 2, 4, 2)
            btn_lay.setSpacing(4)
            btn_open = QPushButton("Open")
            btn_open.setProperty("class", "PrimaryButton")
            pid = proj["project_id"]
            btn_open.clicked.connect(lambda _=False, p=pid: self.openProjectRequested.emit(p))
            btn_copy = QPushButton("Copy")
            btn_copy.clicked.connect(lambda _=False, p=pid: self.duplicateProjectRequested.emit(p))
            btn_lay.addWidget(btn_open)
            btn_lay.addWidget(btn_copy)
            self.recent_table.setCellWidget(row_idx, 4, btn_widget)
            self.recent_table.setRowHeight(row_idx, 36)

        self.templates_list.clear()
        for tpl in self.db.list_templates():
            ps = tpl.page_settings
            tag = "Built-in" if tpl.is_builtin else "Custom"
            text = (
                f"{tpl.name}\n"
                f"  {ps.page_size_name} ({ps.orientation}) | {ps.columns}x{ps.rows} grid | "
                f"{ps.label_width_mm:.1f} x {ps.label_height_mm:.1f} mm [{tag}]"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, tpl.template_id)
            self.templates_list.addItem(item)

    def _selected_template_id(self) -> str | None:
        item = self.templates_list.currentItem()
        if not item:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _on_template_double_click(self, item: QListWidgetItem) -> None:
        tid = item.data(Qt.ItemDataRole.UserRole)
        if tid:
            self.openTemplateDesignerRequested.emit(tid)

    def _on_use_selected_template(self) -> None:
        tid = self._selected_template_id()
        if tid:
            self.createProjectFromTemplateRequested.emit(tid)

    def _on_edit_selected_template(self) -> None:
        tid = self._selected_template_id()
        if tid:
            self.openTemplateDesignerRequested.emit(tid)
