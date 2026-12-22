"""Main desktop window with corporate navigation sidebar and workspace routing."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from src.constants import APP_NAME, APP_VERSION
from src.models.project import Project
from src.models.template import LabelTemplate, new_id
from src.models.validation import sanitize_project_name
from src.services.label_generator import sync_template_to_labels
from src.storage.database import DatabaseManager
from src.ui.icons import get_ui_icon
from src.ui.pages.dashboard_page import DashboardPage
from src.ui.pages.editor_page import LabelEditorPage
from src.ui.pages.import_page import ImportAndMappingPage
from src.ui.pages.preview_export_page import PreviewAndExportPage
from src.ui.pages.projects_page import ProjectsPage
from src.ui.pages.templates_page import TemplatesPage


class NewProjectDialog(QDialog):
    """Modal dialog for creating a new project without overwriting existing ones."""

    def __init__(
        self,
        db: DatabaseManager,
        default_template_id: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Create New Label Project")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        suggested_name = self.db.unique_project_name("Address Labels Project")
        self.name_edit = QLineEdit(suggested_name)
        self.desc_edit = QLineEdit()
        self.desc_edit.setPlaceholderText("Optional notes or department reference")

        self.template_combo = QComboBox()
        templates = self.db.list_templates()
        for tpl in templates:
            self.template_combo.addItem(tpl.name, tpl.template_id)
        if default_template_id:
            idx = self.template_combo.findData(default_template_id)
            if idx >= 0:
                self.template_combo.setCurrentIndex(idx)

        form.addRow("Project Name:", self.name_edit)
        form.addRow("Description:", self.desc_edit)
        form.addRow("Label Template:", self.template_combo)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_accept(self) -> None:
        name = sanitize_project_name(self.name_edit.text())
        if self.db.project_name_exists(name):
            QMessageBox.warning(
                self,
                "Project Exists",
                f"A project named '{name}' already exists. Please choose a unique name.",
            )
            return
        self.accept()

    def build_project(self) -> Project:
        name = sanitize_project_name(self.name_edit.text())
        tid = self.template_combo.currentData()
        tpl = self.db.get_template(tid) if tid else None
        if tpl is None:
            templates = self.db.list_templates()
            tpl = templates[0] if templates else LabelTemplate()
        project = Project(
            project_id=new_id("prj"),
            name=name,
            description=self.desc_edit.text().strip(),
            template_id=tpl.template_id,
            template=tpl.clone(new_name=tpl.name, new_id_flag=False),
        )
        return project


class MainWindow(QMainWindow):
    """Primary desktop window orchestrating all OfficeLabel Pro modules."""

    PAGE_DASHBOARD = 0
    PAGE_PROJECTS = 1
    PAGE_IMPORT = 2
    PAGE_TEMPLATES = 3
    PAGE_EDITOR = 4
    PAGE_PREVIEW = 5

    def __init__(self, db: DatabaseManager, app_icon: QIcon | None = None, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.active_project: Project | None = None

        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        if app_icon and not app_icon.isNull():
            self.setWindowIcon(app_icon)
        self.resize(1360, 860)
        self.setMinimumSize(1080, 700)

        self._build_ui()
        self._connect_signals()
        self._load_initial_state()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Navigation Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("SidebarFrame")
        sidebar.setFixedWidth(232)
        side_lay = QVBoxLayout(sidebar)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.setSpacing(0)

        brand = QFrame()
        brand.setObjectName("BrandHeader")
        brand_lay = QVBoxLayout(brand)
        brand_lay.setContentsMargins(16, 16, 16, 14)
        brand_lay.setSpacing(2)
        lbl_title = QLabel(APP_NAME)
        lbl_title.setObjectName("BrandTitle")
        lbl_sub = QLabel("Corporate Label & Print Suite")
        lbl_sub.setObjectName("BrandSubtitle")
        brand_lay.addWidget(lbl_title)
        brand_lay.addWidget(lbl_sub)
        side_lay.addWidget(brand)

        side_lay.addSpacing(8)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: list[QPushButton] = []

        nav_specs = [
            (" Dashboard", "dashboard", self.PAGE_DASHBOARD),
            (" Projects", "projects", self.PAGE_PROJECTS),
            (" Excel Import && Map", "import", self.PAGE_IMPORT),
            (" Label Templates", "templates", self.PAGE_TEMPLATES),
            (" Label Editor", "editor", self.PAGE_EDITOR),
            (" Preview && Print", "preview", self.PAGE_PREVIEW),
        ]
        for text, icon_name, page_idx in nav_specs:
            btn = QPushButton(text)
            btn.setProperty("class", "NavButton")
            btn.setCheckable(True)
            btn.setIcon(get_ui_icon(icon_name, "#334155", 18))
            btn.clicked.connect(lambda _=False, idx=page_idx: self.navigate_to(idx))
            self._nav_group.addButton(btn, page_idx)
            self._nav_buttons.append(btn)
            side_lay.addWidget(btn)

        side_lay.addStretch(1)

        offline_box = QFrame()
        offline_box.setStyleSheet(
            "QFrame { border-top: 1px solid #E2E8F0; background-color: #F1F5F9; }"
        )
        off_lay = QVBoxLayout(offline_box)
        off_lay.setContentsMargins(14, 10, 14, 10)
        lbl_off = QLabel(f"Version {APP_VERSION}\nOffline Local Workspace")
        lbl_off.setStyleSheet("color: #64748B; font-size: 8pt; border: none;")
        off_lay.addWidget(lbl_off)
        side_lay.addWidget(offline_box)

        main_layout.addWidget(sidebar)

        # Right Area: Top Bar + Stacked Workspace
        right_col = QWidget()
        right_lay = QVBoxLayout(right_col)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(54)
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(20, 8, 20, 8)
        tb_lay.setSpacing(10)

        self.page_title_label = QLabel("Dashboard")
        self.page_title_label.setObjectName("PageTitle")
        tb_lay.addWidget(self.page_title_label)
        tb_lay.addStretch(1)

        self.active_project_badge = QLabel("No Project Open")
        self.active_project_badge.setObjectName("ActiveProjectBadge")
        tb_lay.addWidget(self.active_project_badge)

        self.btn_top_save = QPushButton(" Save Project")
        self.btn_top_save.setIcon(get_ui_icon("save", "#334155"))
        self.btn_top_save.clicked.connect(self._save_active_project)
        tb_lay.addWidget(self.btn_top_save)

        btn_top_new = QPushButton(" New Project")
        btn_top_new.setProperty("class", "PrimaryButton")
        btn_top_new.setIcon(get_ui_icon("plus", "#FFFFFF"))
        btn_top_new.clicked.connect(lambda: self.create_new_project())
        tb_lay.addWidget(btn_top_new)

        right_lay.addWidget(top_bar)

        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage(self.db)
        self.projects_page = ProjectsPage(self.db)
        self.import_page = ImportAndMappingPage(self.db)
        self.templates_page = TemplatesPage(self.db)
        self.editor_page = LabelEditorPage(self.db)
        self.preview_page = PreviewAndExportPage(self.db)

        self.stack.addWidget(self.dashboard_page)
        self.stack.addWidget(self.projects_page)
        self.stack.addWidget(self.import_page)
        self.stack.addWidget(self.templates_page)
        self.stack.addWidget(self.editor_page)
        self.stack.addWidget(self.preview_page)
        right_lay.addWidget(self.stack, 1)

        main_layout.addWidget(right_col, 1)

        status = QStatusBar()
        self.setStatusBar(status)
        status.showMessage("Ready - All projects and templates stored locally.")

    def _connect_signals(self) -> None:
        # Dashboard
        self.dashboard_page.newProjectRequested.connect(lambda: self.create_new_project())
        self.dashboard_page.importExcelRequested.connect(self._quick_upload_excel)
        self.dashboard_page.quickExportPdfRequested.connect(self._quick_export_pdf)
        self.dashboard_page.openProjectRequested.connect(self.open_project)
        self.dashboard_page.duplicateProjectRequested.connect(self._duplicate_project_and_refresh)
        self.dashboard_page.openTemplateDesignerRequested.connect(self._open_template_in_designer)
        self.dashboard_page.createProjectFromTemplateRequested.connect(
            lambda tid: self.create_new_project(default_template_id=tid)
        )
        self.dashboard_page.backupRequested.connect(self.projects_page.run_backup)

        # Projects
        self.projects_page.newProjectRequested.connect(lambda: self.create_new_project())
        self.projects_page.openProjectRequested.connect(self.open_project)
        self.projects_page.projectDeleted.connect(self._on_project_deleted)
        self.projects_page.databaseRestored.connect(self._on_database_restored)

        # Import & Mapping
        self.import_page.projectUpdated.connect(self._on_active_project_mutated)
        self.import_page.proceedToEditorRequested.connect(lambda: self.navigate_to(self.PAGE_EDITOR))
        self.import_page.proceedToPreviewRequested.connect(lambda: self.navigate_to(self.PAGE_PREVIEW))
        self.import_page.ensureProjectRequested.connect(self.ensure_active_project)

        # Templates
        self.templates_page.templateAppliedToProject.connect(self._apply_template_to_active_project)

        # Editor
        self.editor_page.projectUpdated.connect(self._on_active_project_mutated)
        self.editor_page.openPreviewRequested.connect(lambda: self.navigate_to(self.PAGE_PREVIEW))

        # Preview
        self.preview_page.editLabelInEditorRequested.connect(self._jump_to_editor_for_label)
        self.preview_page.projectUpdated.connect(self._on_active_project_mutated)

    def _load_initial_state(self) -> None:
        projects = self.db.list_projects(limit=1)
        if projects:
            self.open_project(projects[0]["project_id"], switch_page=False)
        else:
            self._sync_project_to_pages()
        self.navigate_to(self.PAGE_DASHBOARD)

    def ensure_active_project(self, base_name: str = "Label Project") -> Project:
        """Create and activate a ready-to-use workspace project if none is currently open."""
        if self.active_project is not None:
            return self.active_project
        tpl = self.db.get_template("builtin_a4_2x6_exec")
        if tpl is None:
            templates = self.db.list_templates()
            tpl = templates[0] if templates else LabelTemplate()
        proj = Project(
            project_id=new_id("prj"),
            name=self.db.unique_project_name(base_name),
            template_id=tpl.template_id,
            template=tpl.clone(new_name=tpl.name, new_id_flag=False),
        )
        self.db.save_project(proj)
        self.active_project = proj
        self._sync_project_to_pages()
        self.statusBar().showMessage(f"Initialized project '{proj.name}'.", 4000)
        return proj

    def navigate_to(self, page_idx: int) -> None:
        titles = {
            self.PAGE_DASHBOARD: "Dashboard",
            self.PAGE_PROJECTS: "Project Management",
            self.PAGE_IMPORT: "Excel Import & Column Mapping",
            self.PAGE_TEMPLATES: "Label Template Designer",
            self.PAGE_EDITOR: "Label Editor",
            self.PAGE_PREVIEW: "Live Preview, PDF Export & Print",
        }
        # Auto-initialize a workspace project seamlessly so user can jump straight to Import/Editor/Preview
        if page_idx in (self.PAGE_IMPORT, self.PAGE_EDITOR, self.PAGE_PREVIEW) and self.active_project is None:
            self.ensure_active_project()

        self.stack.setCurrentIndex(page_idx)
        self._nav_buttons[page_idx].setChecked(True)
        self.page_title_label.setText(titles.get(page_idx, APP_NAME))

        if page_idx == self.PAGE_DASHBOARD:
            self.dashboard_page.refresh()
        elif page_idx == self.PAGE_PROJECTS:
            self.projects_page.refresh()
        elif page_idx == self.PAGE_TEMPLATES:
            self.templates_page.refresh()
        elif page_idx == self.PAGE_EDITOR:
            self.editor_page.set_project(self.active_project)
        elif page_idx == self.PAGE_PREVIEW:
            self.preview_page.set_project(self.active_project)

    def create_new_project(
        self,
        default_template_id: str | None = None,
        navigate_after: bool = True,
    ) -> bool:
        dlg = NewProjectDialog(self.db, default_template_id=default_template_id, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return False
        proj = dlg.build_project()
        self.db.save_project(proj, allow_overwrite=False)
        self.active_project = proj
        self._sync_project_to_pages()
        self.statusBar().showMessage(f"Created project '{proj.name}'.", 5000)
        if navigate_after:
            self.navigate_to(self.PAGE_IMPORT)
        return True

    def _quick_upload_excel(self) -> None:
        self.ensure_active_project("Label Project")
        self.navigate_to(self.PAGE_IMPORT)
        self.import_page.browse_spreadsheet()

    def _quick_export_pdf(self) -> None:
        if self.active_project is None or not self.active_project.contacts:
            self._quick_upload_excel()
            if self.active_project and self.active_project.labels:
                self.import_page.generate_and_export_pdf()
            return
        self.import_page.generate_and_export_pdf()

    def open_project(self, project_id: str, switch_page: bool = True) -> None:
        proj = self.db.get_project(project_id, touch_opened=True)
        if not proj:
            QMessageBox.warning(self, "Project Not Found", "The selected project could not be loaded.")
            return
        self.active_project = proj
        self._sync_project_to_pages()
        self.statusBar().showMessage(f"Opened project '{proj.name}'.", 5000)
        if switch_page:
            target = self.PAGE_EDITOR if proj.labels else self.PAGE_IMPORT
            self.navigate_to(target)

    def _duplicate_project_and_refresh(self, project_id: str) -> None:
        dup = self.db.duplicate_project(project_id)
        if dup:
            self.dashboard_page.refresh()
            self.projects_page.refresh()
            self.statusBar().showMessage(f"Created copy '{dup.name}'.", 5000)

    def _open_template_in_designer(self, template_id: str) -> None:
        self.navigate_to(self.PAGE_TEMPLATES)
        self.templates_page.select_template(template_id)

    def _apply_template_to_active_project(self, template_id: str) -> None:
        if self.active_project is None:
            if not self.create_new_project(default_template_id=template_id):
                return
            return
        tpl = self.db.get_template(template_id)
        if not tpl:
            return
        self.active_project.template_id = tpl.template_id
        self.active_project.template = tpl.clone(new_name=tpl.name, new_id_flag=False)
        sync_template_to_labels(self.active_project, preserve_custom_overrides=True)
        self.db.save_project(self.active_project)
        self._sync_project_to_pages()
        QMessageBox.information(
            self,
            "Template Applied",
            f"Applied template '{tpl.name}' to project '{self.active_project.name}'.",
        )
        self.navigate_to(self.PAGE_EDITOR)

    def _jump_to_editor_for_label(self, label_id: str) -> None:
        self.navigate_to(self.PAGE_EDITOR)
        self.editor_page.set_project(self.active_project, select_label_id=label_id)

    def _save_active_project(self) -> None:
        if not self.active_project:
            QMessageBox.information(self, "No Active Project", "Open or create a project first.")
            return
        self.db.save_project(self.active_project)
        self._update_header_badge()
        self.statusBar().showMessage(f"Saved '{self.active_project.name}' locally.", 4000)

    def _on_active_project_mutated(self) -> None:
        self._update_header_badge()
        self.dashboard_page.refresh()
        self.projects_page.refresh()

    def _on_project_deleted(self, deleted_id: str) -> None:
        if self.active_project and self.active_project.project_id == deleted_id:
            self.active_project = None
            self._sync_project_to_pages()
        self.dashboard_page.refresh()

    def _on_database_restored(self) -> None:
        self.active_project = None
        self._load_initial_state()

    def _sync_project_to_pages(self) -> None:
        pid = self.active_project.project_id if self.active_project else None
        self.projects_page.set_active_project_id(pid)
        self.import_page.set_project(self.active_project)
        self.editor_page.set_project(self.active_project)
        self.preview_page.set_project(self.active_project)
        self.dashboard_page.refresh()
        self.projects_page.refresh()
        self._update_header_badge()

    def _update_header_badge(self) -> None:
        if not self.active_project:
            self.active_project_badge.setText("No Project Open")
            self.btn_top_save.setEnabled(False)
        else:
            cnt = len(self.active_project.active_labels())
            self.active_project_badge.setText(
                f"Active: {self.active_project.name}  ({cnt} labels)"
            )
            self.btn_top_save.setEnabled(True)
