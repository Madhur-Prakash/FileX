"""Colours, fonts, the app icon and the stylesheet shared by every FileX window."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

ACCENT = QColor("#f4602c")
ACCENT_DEEP = QColor("#e8412f")
ACCENT_SOFT = QColor("#ff9a3c")
INK = QColor("#3b1d10")
INK_SOFT = QColor("#8a5a44")
CREAM = QColor("#fff6ef")
PEACH = QColor("#ffe2cc")
SEGMENT = QColor(255, 236, 222, 235)
SEGMENT_DISABLED = QColor(240, 228, 220, 170)

ICON_FONT_FAMILIES = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
TEXT_FONT_FAMILIES = ("Segoe UI Variable Text", "Segoe UI")


def apply(app) -> None:
    """Fusion style, the warm palette (so native checkboxes and selections are orange) and the stylesheet."""
    from PySide6.QtGui import QPalette

    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in ((QPalette.ColorRole.Window, CREAM), (QPalette.ColorRole.Base, QColor("white")),
                        (QPalette.ColorRole.Button, QColor("white")), (QPalette.ColorRole.Highlight, ACCENT),
                        (QPalette.ColorRole.HighlightedText, QColor("white")), (QPalette.ColorRole.WindowText, INK),
                        (QPalette.ColorRole.Text, INK), (QPalette.ColorRole.ButtonText, INK)):
        palette.setColor(role, color)
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


def text_font(size: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(list(TEXT_FONT_FAMILIES))
    font.setPointSizeF(size)
    font.setWeight(weight)
    return font


def icon_font(size: float) -> QFont:
    font = QFont()
    font.setFamilies(list(ICON_FONT_FAMILIES))
    font.setPointSizeF(size)
    return font


def glyph_icon(glyph: str, size: int = 20, color: QColor = INK) -> QIcon:
    """A QIcon drawn from an icon-font glyph."""
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setFont(icon_font(size * 0.55))
    painter.setPen(color)
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return QIcon(pixmap)


def accent_gradient(rect: QRectF) -> QLinearGradient:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0, ACCENT_SOFT)
    gradient.setColorAt(1, ACCENT_DEEP)
    return gradient


def app_icon() -> QIcon:
    """The FileX mark: a document with a folded corner on an orange disc."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_draw_logo(size))
    return icon


def _draw_logo(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    disc = QRectF(0.5, 0.5, size - 1, size - 1)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(accent_gradient(disc))
    painter.drawEllipse(disc)

    w, h = size * 0.42, size * 0.52
    x, y = (size - w) / 2, (size - h) / 2
    fold = w * 0.32
    page = QPainterPath(QPointF(x, y))
    page.lineTo(x + w - fold, y)
    page.lineTo(x + w, y + fold)
    page.lineTo(x + w, y + h)
    page.lineTo(x, y + h)
    page.closeSubpath()
    painter.setBrush(QColor(255, 255, 255, 245))
    painter.drawPath(page)
    corner = QPainterPath(QPointF(x + w - fold, y))
    corner.lineTo(x + w - fold, y + fold)
    corner.lineTo(x + w, y + fold)
    corner.closeSubpath()
    painter.setBrush(PEACH)
    painter.drawPath(corner)
    if size >= 24:
        pen = QPen(ACCENT_DEEP, max(1.0, size * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for i in range(3):
            ly = y + h * (0.42 + i * 0.17)
            painter.drawLine(QPointF(x + w * 0.2, ly), QPointF(x + w * (0.8 if i < 2 else 0.55), ly))
    painter.end()
    return pixmap


STYLESHEET = f"""
QWidget {{
    color: {INK.name()};
    font-family: "Segoe UI Variable Text", "Segoe UI";
    font-size: 10pt;
}}
QDialog, QMainWindow, #Surface {{
    background: {CREAM.name()};
}}
QLabel#Title {{ font-size: 15pt; font-weight: 600; }}
QLabel#Subtle {{ color: {INK_SOFT.name()}; }}
QLabel#Section {{ color: {INK_SOFT.name()}; font-size: 8.5pt; font-weight: 600; }}
QPushButton {{
    background: #ffffff;
    border: 1px solid #f0d6c4;
    border-radius: 8px;
    padding: 6px 14px;
}}
QPushButton:hover {{ background: #fff1e6; border-color: #f4b48f; }}
QPushButton:pressed {{ background: #ffe2cc; }}
QPushButton:disabled {{ color: #c2a898; background: #fbf3ee; }}
QPushButton#Primary {{
    color: white;
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT_SOFT.name()}, stop:1 {ACCENT_DEEP.name()});
    font-weight: 600;
    padding: 7px 18px;
}}
QPushButton#Primary:hover {{ background: {ACCENT.name()}; }}
QPushButton#Primary:disabled {{ background: #f3c3ad; }}
QPushButton#Chip {{
    border-radius: 13px;
    padding: 4px 8px;
    min-width: 24px;
}}
QPushButton#Chip:checked {{ background: {ACCENT.name()}; color: white; border-color: {ACCENT.name()}; }}
QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px;
}}
QToolButton:hover {{ background: #fff1e6; border-color: #f4d2bb; }}
QToolButton:checked {{ background: #ffe2cc; border-color: #f4b48f; }}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{
    background: white;
    border: 1px solid #f0d6c4;
    border-radius: 7px;
    padding: 4px 8px;
    selection-background-color: {ACCENT.name()};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT.name()}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QSlider::groove:horizontal {{ height: 4px; background: #f3dccc; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT.name()}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: white; border: 2px solid {ACCENT.name()};
    width: 14px; height: 14px; margin: -7px 0; border-radius: 9px;
}}
QListWidget, QTableWidget {{
    background: white;
    border: 1px solid #f0d6c4;
    border-radius: 10px;
}}
QListWidget::item:selected, QTableWidget::item:selected {{ background: #ffe2cc; color: {INK.name()}; }}
QHeaderView::section {{ background: #fff1e6; border: none; padding: 5px; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #f0cdb6; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #f0cdb6; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: #f3dccc; border: none; border-radius: 3px; height: 6px; }}
QProgressBar::chunk {{ background: {ACCENT.name()}; border-radius: 3px; }}
QToolTip {{ background: {INK.name()}; color: white; border: none; padding: 5px 8px; border-radius: 6px; }}
QMenu {{ background: white; border: 1px solid #f0d6c4; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: #ffe2cc; color: {INK.name()}; }}
"""
