"""Precision millimetre numeric input spinbox."""

from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox


class MmSpinBox(QDoubleSpinBox):
    """Double spinbox formatted in millimetres with configurable range and step."""

    def __init__(
        self,
        minimum: float = 0.0,
        maximum: float = 1000.0,
        step: float = 0.5,
        decimals: int = 3,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setRange(minimum, maximum)
        self.setSingleStep(step)
        self.setDecimals(decimals)
        self.setSuffix(" mm")
        self.setMinimumWidth(96)
        self.setKeyboardTracking(False)
