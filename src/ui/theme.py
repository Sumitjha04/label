"""Corporate stylesheet and palette definitions for OfficeLabel Pro."""

from __future__ import annotations

CORPORATE_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #F4F6F9;
    color: #0F172A;
    font-family: "Segoe UI", "Calibri", "Arial", sans-serif;
    font-size: 9.5pt;
}

QWidget {
    color: #1E293B;
    font-family: "Segoe UI", "Calibri", "Arial", sans-serif;
}

/* Navigation Sidebar */
#SidebarFrame {
    background-color: #F8FAFC;
    border-right: 1px solid #CBD5E1;
}

#BrandHeader {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
}

#BrandTitle {
    font-size: 11.5pt;
    font-weight: 700;
    color: #0F172A;
}

#BrandSubtitle {
    font-size: 8pt;
    color: #64748B;
}

QPushButton.NavButton {
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 0px;
    background-color: transparent;
    color: #334155;
    font-size: 9.5pt;
    font-weight: 500;
}

QPushButton.NavButton:hover {
    background-color: #EEF2F7;
    color: #0F172A;
}

QPushButton.NavButton:checked {
    background-color: #EFF6FF;
    color: #1D4ED8;
    border-left: 3px solid #1D4ED8;
    font-weight: 600;
}

/* Top Workspace Header */
#TopBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
}

#PageTitle {
    font-size: 13pt;
    font-weight: 600;
    color: #0F172A;
}

#ActiveProjectBadge {
    background-color: #EFF6FF;
    color: #1E40AF;
    border: 1px solid #BFDBFE;
    border-radius: 4px;
    padding: 4px 10px;
    font-size: 8.5pt;
    font-weight: 600;
}

/* Cards & Panels */
QFrame.Card, QGroupBox {
    background-color: #FFFFFF;
    border: 1px solid #DCE3EC;
    border-radius: 6px;
}

QGroupBox {
    margin-top: 10px;
    padding-top: 14px;
    font-weight: 600;
    color: #334155;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    background-color: #FFFFFF;
    color: #1E293B;
}

QLabel.SectionHeading {
    font-size: 10.5pt;
    font-weight: 600;
    color: #0F172A;
}

QLabel.MutedText {
    color: #64748B;
    font-size: 8.5pt;
}

QLabel.WarningBanner {
    background-color: #FEF3C7;
    color: #92400E;
    border: 1px solid #F59E0B;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 8.5pt;
}

QLabel.ErrorBanner {
    background-color: #FEE2E2;
    color: #991B1B;
    border: 1px solid #EF4444;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 8.5pt;
}

QLabel.SuccessBanner {
    background-color: #DCFCE7;
    color: #166534;
    border: 1px solid #22C55E;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 8.5pt;
}

/* Buttons */
QPushButton {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 6px 12px;
    font-weight: 500;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}

QPushButton:pressed {
    background-color: #E2E8F0;
}

QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton.PrimaryButton {
    background-color: #1D4ED8;
    color: #FFFFFF;
    border: 1px solid #1E40AF;
    font-weight: 600;
}

QPushButton.PrimaryButton:hover {
    background-color: #1E40AF;
}

QPushButton.PrimaryButton:pressed {
    background-color: #1E3A8A;
}

QPushButton.PrimaryButton:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #FFFFFF;
}

QPushButton.DangerButton {
    background-color: #FFFFFF;
    color: #B91C1C;
    border: 1px solid #FCA5A5;
}

QPushButton.DangerButton:hover {
    background-color: #FEF2F2;
    border-color: #EF4444;
}

QPushButton:checked.ToggleButton {
    background-color: #DBEAFE;
    color: #1E40AF;
    border: 1px solid #3B82F6;
    font-weight: 600;
}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 4px 8px;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {
    border: 1px solid #2563EB;
}

/* Tables & Lists */
QTableWidget, QTableView, QListWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    border: 1px solid #DCE3EC;
    border-radius: 4px;
    gridline-color: #E2E8F0;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}

QHeaderView::section {
    background-color: #F1F5F9;
    color: #334155;
    border: none;
    border-right: 1px solid #DCE3EC;
    border-bottom: 1px solid #CBD5E1;
    padding: 6px 8px;
    font-weight: 600;
    font-size: 8.5pt;
}

QTabWidget::pane {
    border: 1px solid #DCE3EC;
    background-color: #FFFFFF;
    border-radius: 4px;
}

QTabBar::tab {
    background-color: #F1F5F9;
    color: #475569;
    border: 1px solid #DCE3EC;
    border-bottom: none;
    padding: 7px 14px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-weight: 500;
}

QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #1D4ED8;
    font-weight: 600;
}

QStatusBar {
    background-color: #FFFFFF;
    border-top: 1px solid #E2E8F0;
    color: #475569;
    font-size: 8.5pt;
}

QScrollArea {
    border: none;
    background-color: #FFFFFF;
}

QScrollArea > QWidget > QWidget {
    background-color: #FFFFFF;
}
"""
