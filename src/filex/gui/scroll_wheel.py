"""The mouse wheel scrolls; it never changes a setting.

By default Qt lets the wheel change a drop-down, a number box or a slider as the pointer
passes over it, so scrolling through a settings page can quietly change a choice. FileX
sends the wheel to the scrollable area around the control instead (or drops it when there
is none), so a value changes only when it is clicked, dragged or typed.
"""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtWidgets import QAbstractScrollArea, QAbstractSpinBox, QComboBox, QSlider, QWidget

_GUARDED = (QComboBox, QAbstractSpinBox, QSlider)


class WheelGuard(QObject):
    """An application-wide event filter: see the module docstring."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt's name)
        if event.type() != QEvent.Type.Wheel or not isinstance(watched, _GUARDED):
            return False
        area = _scroll_area(watched)
        if area is not None:
            sideways = abs(event.angleDelta().x()) > abs(event.angleDelta().y())
            bar = area.horizontalScrollBar() if sideways else area.verticalScrollBar()
            QCoreApplication.sendEvent(bar, event)
        return True  # the control itself never sees it


def _scroll_area(widget: QWidget) -> QAbstractScrollArea | None:
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, QAbstractScrollArea):
        parent = parent.parentWidget()
    return parent


def install(app) -> None:
    """Once per application; the guard lives as long as the app (its parent)."""
    if app.property("filex_wheel_guard"):
        return
    app.installEventFilter(WheelGuard(app))
    app.setProperty("filex_wheel_guard", True)
