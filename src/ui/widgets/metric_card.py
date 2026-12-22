"""Dashboard KPI metric card widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class MetricCard(QFrame):
    """Clean corporate summary card displaying a key numeric metric."""

    def __init__(self, title: str, value: str = "0", subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setProperty("class", "Card")
        self.setObjectName("MetricCard")
        self.setStyleSheet(
            """
            #MetricCard {
                background-color: #FFFFFF;
                border: 1px solid #DCE3EC;
                border-radius: 6px;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("color: #64748B; font-size: 8.5pt; font-weight: 600;")

        self.value_label = QLabel(value)
        self.value_label.setStyleSheet("color: #0F172A; font-size: 20pt; font-weight: 700;")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setStyleSheet("color: #64748B; font-size: 8pt;")
        self.subtitle_label.setWordWrap(True)

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.subtitle_label)

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        self.value_label.setText(value)
        if subtitle is not None:
            self.subtitle_label.setText(subtitle)
