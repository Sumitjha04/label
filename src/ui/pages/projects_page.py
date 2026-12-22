"""Project management, local data deletion, and offline backup/restore page (Module I)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.storage.backup import create_backup_archive, restore_backup_archive
from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon


class ProjectsPage(QWidget):
    """Manage local SQLite projects, duplicates, imported data clearing, and backups."""

    newProjectRequested = Signal()
    openProjectRequested = Signal(str)
    projectDeleted = Signal(str)
    databaseRestored = Signal()

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self._active_project_id: str | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        # Toolbar
        bar = QFrame()
        bar.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(12, 10, 12, 10)
        bar_lay.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search projects by name or spreadsheet file...")
        self.search_input.textChanged.connect(self.refresh)
        bar_lay.addWidget(self.search_input, 1)

        btn_new = QPushButton(" New Project")
        btn_new.setProperty("class", "PrimaryButton")
        btn_new.setIcon(get_ui_icon("plus", "#FFFFFF"))
        btn_new.clicked.connect(self.newProjectRequested.emit)

        btn_open = QPushButton(" Open")
        btn_open.clicked.connect(self._open_selected)

        btn_dup = QPushButton(" Create Copy")
        btn_dup.setIcon(get_ui_icon("copy", "#334155"))
        btn_dup.clicked.connect(self._duplicate_selected)

        btn_rename = QPushButton(" Rename")
        btn_rename.clicked.connect(self._rename_selected)

        btn_clear_data = QPushButton(" Clear Imported Data")
        btn_clear_data.clicked.connect(self._clear_imported_data)

        btn_delete = QPushButton(" Delete Project")
        btn_delete.setProperty("class", "DangerButton")
        btn_delete.setIcon(get_ui_icon("trash", "#B91C1C"))
        btn_delete.clicked.connect(self._delete_selected)

        for b in (btn_new, btn_open, btn_dup, btn_rename, btn_clear_data, btn_delete):
            bar_lay.addWidget(b)
        root.addWidget(bar)

        # Projects table
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Project Name", "Spreadsheet", "Worksheet", "Contacts", "Active Labels", "Updated", "Last Opened"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self._open_selected)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, 1)

        # Offline Backup & Restore Footer
        sec_card = QFrame()
        sec_card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 6px; }"
        )
        sec_lay = QHBoxLayout(sec_card)
        sec_lay.setContentsMargins(14, 10, 14, 10)
        sec_lay.setSpacing(10)

        lbl_sec = QLabel(
            f"Local Offline Storage: {self.db.db_path}  (No cloud sync or external network connections)"
        )
        lbl_sec.setStyleSheet("color: #475569; font-size: 8.5pt; border: none;")
        sec_lay.addWidget(lbl_sec, 1)

        btn_backup = QPushButton(" Backup All Data...")
        btn_backup.setIcon(get_ui_icon("backup", "#334155"))
        btn_backup.clicked.connect(self.run_backup)

        btn_restore = QPushButton(" Restore Backup...")
        btn_restore.clicked.connect(self.run_restore)

        sec_lay.addWidget(btn_backup)
        sec_lay.addWidget(btn_restore)
        root.addWidget(sec_card)

    def set_active_project_id(self, project_id: str | None) -> None:
        self._active_project_id = project_id

    def refresh(self) -> None:
        query = self.search_input.text().strip().lower()
        projects = self.db.list_projects()
        if query:
            projects = [
                p
                for p in projects
                if query in p["name"].lower() or query in (p["source_file_path"] or "").lower()
            ]

        self.table.setRowCount(0)
        for idx, p in enumerate(projects):
            self.table.insertRow(idx)
            name_text = p["name"] + ("  [Active]" if p["project_id"] == self._active_project_id else "")
            item_name = QTableWidgetItem(name_text)
            item_name.setData(Qt.ItemDataRole.UserRole, p["project_id"])
            self.table.setItem(idx, 0, item_name)
            self.table.setItem(idx, 1, QTableWidgetItem(p["source_file_path"] or "—"))
            self.table.setItem(idx, 2, QTableWidgetItem(p["source_sheet_name"] or "—"))
            c_item = QTableWidgetItem(str(p["contact_count"]))
            c_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(idx, 3, c_item)
            l_item = QTableWidgetItem(str(p["label_count"]))
            l_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(idx, 4, l_item)
            self.table.setItem(idx, 5, QTableWidgetItem((p["updated_at"] or "")[:16].replace("T", " ")))
            self.table.setItem(idx, 6, QTableWidgetItem((p["last_opened_at"] or "")[:16].replace("T", " ")))

    def _selected_project_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _open_selected(self) -> None:
        pid = self._selected_project_id()
        if not pid:
            QMessageBox.information(self, "Select Project", "Please select a project to open.")
            return
        self.openProjectRequested.emit(pid)

    def _duplicate_selected(self) -> None:
        pid = self._selected_project_id()
        if not pid:
            QMessageBox.information(self, "Select Project", "Please select a project to copy.")
            return
        copy_proj = self.db.duplicate_project(pid)
        if copy_proj:
            self.refresh()
            QMessageBox.information(
                self, "Project Copied", f"Created project copy '{copy_proj.name}'."
            )

    def _rename_selected(self) -> None:
        pid = self._selected_project_id()
        if not pid:
            QMessageBox.information(self, "Select Project", "Please select a project to rename.")
            return
        proj = self.db.get_project(pid)
        if not proj:
            return
        new_name, ok = QInputDialog.getText(
            self, "Rename Project", "Enter new project name:", text=proj.name
        )
        if not ok or not new_name.strip():
            return
        cleaned = new_name.strip()
        if self.db.project_name_exists(cleaned, exclude_id=pid):
            QMessageBox.warning(
                self,
                "Duplicate Name",
                f"A project named '{cleaned}' already exists. Choose a different name.",
            )
            return
        proj.name = cleaned
        self.db.save_project(proj)
        self.refresh()

    def _clear_imported_data(self) -> None:
        pid = self._selected_project_id()
        if not pid:
            QMessageBox.information(
                self, "Select Project", "Please select a project whose imported data should be cleared."
            )
            return
        reply = QMessageBox.question(
            self,
            "Clear Imported Data",
            "Remove all imported Excel contacts, mappings, and generated labels from this project?\n"
            "The project entry and template layout will be kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.clear_project_imported_data(pid)
            self.refresh()
            if pid == self._active_project_id:
                self.openProjectRequested.emit(pid)

    def _delete_selected(self) -> None:
        pid = self._selected_project_id()
        if not pid:
            QMessageBox.information(self, "Select Project", "Please select a project to delete.")
            return
        proj = self.db.get_project(pid)
        name = proj.name if proj else pid
        reply = QMessageBox.warning(
            self,
            "Confirm Project Deletion",
            f"Permanently delete project '{name}' and all its imported contacts and labels?\n"
            "This action cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_project(pid)
            self.refresh()
            self.projectDeleted.emit(pid)

    def run_backup(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Offline Database Backup",
            "OfficeLabelPro_Backup.olpbackup",
            "OfficeLabel Backup (*.olpbackup);;ZIP Archive (*.zip)",
        )
        if not path:
            return
        try:
            dest = create_backup_archive(self.db.db_path, path)
            QMessageBox.information(
                self,
                "Backup Complete",
                f"Offline backup saved successfully:\n{dest}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Backup Failed", str(exc))

    def run_restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Restore Offline Database Backup",
            "",
            "OfficeLabel Backup (*.olpbackup *.zip);;All Files (*.*)",
        )
        if not path:
            return
        reply = QMessageBox.warning(
            self,
            "Confirm Restore",
            "Restoring a backup will replace all current local projects, templates, and mapping profiles.\n"
            "A safety copy of the current database will be saved automatically. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            restore_backup_archive(path, self.db.db_path)
            self.refresh()
            self.databaseRestored.emit()
            QMessageBox.information(
                self,
                "Restore Complete",
                "Local projects and templates have been restored successfully.",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))
