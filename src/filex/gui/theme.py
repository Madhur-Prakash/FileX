"""Colours, fonts, the app icon and the stylesheet shared by every FileX window.

The look is "Daylight": warm paper-white surfaces and near-black text, like a native
Windows 11 app, with raspberry-to-coral for the main actions and the lit wheel option.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

BG = QColor("#f6f3ef")
SURFACE = QColor("#ffffff")
RAISED = QColor("#efebe6")
HOVER = QColor("#e9e3dc")
BORDER = QColor("#e3ddd5")
BORDER_STRONG = QColor("#cfc7bd")
TEXT = QColor("#1c1917")
TEXT_SOFT = QColor("#6b635b")
TEXT_FAINT = QColor("#a8a097")
ACCENT = QColor("#e11d48")       # raspberry: primary buttons, checks, selection, labels
ACCENT_SOFT = QColor("#f97354")  # coral: the other end of the accent gradient
ACCENT_DEEP = QColor("#be123c")
ON_ACCENT = QColor("#ffffff")    # text on the accent
SUCCESS = QColor("#15803d")
WARNING = QColor("#b45309")
DANGER = QColor("#dc2626")
SEGMENT = QColor(242, 238, 233, 250)
SEGMENT_DISABLED = QColor(238, 234, 229, 150)
GLASS = (QColor(255, 255, 255, 248), QColor(243, 239, 234, 248))  # the disc behind the wheel, top to edge
PAPER = QColor("#ddd5cb")        # the folded corner on file icons

ICON_FONT_FAMILIES = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
TEXT_FONT_FAMILIES = ("Segoe UI Variable Text", "Segoe UI")
ASSETS = Path(__file__).parent / "assets"


def apply(app) -> None:
    """Fusion style, the light palette (for whatever the stylesheet does not cover) and the stylesheet."""
    from PySide6.QtGui import QPalette

    try:  # light title bars on Windows, even in dark mode; Qt 6.8 and later
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass
    from . import scroll_wheel

    scroll_wheel.install(app)  # the wheel scrolls pages; it never changes a drop-down or number
    app.setStyle("Fusion")
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in ((roles.Window, BG), (roles.WindowText, TEXT), (roles.Base, SURFACE),
                        (roles.AlternateBase, RAISED), (roles.Button, RAISED), (roles.ButtonText, TEXT),
                        (roles.Text, TEXT), (roles.BrightText, TEXT), (roles.PlaceholderText, TEXT_FAINT),
                        (roles.Highlight, ACCENT), (roles.HighlightedText, ON_ACCENT),
                        (roles.ToolTipBase, RAISED), (roles.ToolTipText, TEXT), (roles.Link, ACCENT),
                        (roles.Light, SURFACE), (roles.Midlight, RAISED), (roles.Mid, BORDER),
                        (roles.Dark, BORDER_STRONG), (roles.Shadow, QColor("black"))):
        palette.setColor(role, color)
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, TEXT_FAINT)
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


def accent_gradient(rect: QRectF) -> QLinearGradient:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0, ACCENT_SOFT)
    gradient.setColorAt(1, ACCENT_DEEP)
    return gradient


# --- the app icon -------------------------------------------------------------------------

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def app_icon() -> QIcon:
    """The FileX mark: an F whose top bar is a page with a folded corner, on a paper-white tile."""
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(draw_logo(size))
    return icon


def draw_logo(size: int) -> QPixmap:
    """The mark at one size. It is laid out on a 32-unit grid; up to 64 px every edge is
    rounded to a whole pixel, so the small sizes stay sharp instead of going soft."""
    unit = size / 32

    def px(value: float) -> float:
        return float(round(value * unit)) if size <= 64 else value * unit

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)

    inset = px(1) if size >= 32 else 0.0
    tile = QRectF(inset, inset, size - 2 * inset, size - 2 * inset)
    radius = tile.width() * 0.225
    fill = QLinearGradient(tile.topLeft(), tile.bottomLeft())
    fill.setColorAt(0, QColor("#ffffff"))
    fill.setColorAt(1, QColor("#f3eee8"))
    painter.setBrush(fill)
    painter.drawRoundedRect(tile, radius, radius)
    if size >= 24:  # a hairline so the tile holds its edge on a light taskbar
        edge = max(1.0, size / 128)
        painter.setPen(QPen(QColor(120, 100, 80, 70), edge))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        half = edge / 2
        painter.drawRoundedRect(tile.adjusted(half, half, -half, -half), radius - half, radius - half)
        painter.setPen(Qt.PenStyle.NoPen)

    stroke = max(2.0, px(4))
    left, top = px(10), px(8)
    height = px(16)
    top_bar, mid_bar = px(13), px(10)
    mid_top = top + px(7)
    fold = stroke if size >= 32 else 0.0  # the end of the top bar, folded over corner to corner

    letter = QPainterPath()
    letter.moveTo(left, top)
    letter.lineTo(left + top_bar - fold, top)
    letter.lineTo(left + top_bar, top + fold)
    letter.lineTo(left + top_bar, top + stroke)
    letter.lineTo(left + stroke, top + stroke)
    letter.lineTo(left + stroke, mid_top)
    letter.lineTo(left + mid_bar, mid_top)
    letter.lineTo(left + mid_bar, mid_top + stroke)
    letter.lineTo(left + stroke, mid_top + stroke)
    letter.lineTo(left + stroke, top + height)
    letter.lineTo(left, top + height)
    letter.closeSubpath()
    ink = QLinearGradient(QPointF(left, top), QPointF(left + top_bar, top + height))
    ink.setColorAt(0, QColor("#f43f5e"))
    ink.setColorAt(1, QColor("#f97354"))
    painter.setBrush(ink)
    painter.drawPath(letter)

    if fold:  # the folded-over corner of the page
        flap = QPainterPath(QPointF(left + top_bar - fold, top))
        flap.lineTo(left + top_bar - fold, top + fold)
        flap.lineTo(left + top_bar, top + fold)
        flap.closeSubpath()
        painter.setBrush(QColor("#9f1239"))
        painter.drawPath(flap)
    painter.end()
    return pixmap


def _asset(name: str) -> str:
    return ASSETS.joinpath(name).as_posix()


STYLESHEET = f"""
QWidget {{
    color: {TEXT.name()};
    font-family: "Segoe UI Variable Text", "Segoe UI";
    font-size: 10pt;
}}
QDialog, QMainWindow, QScrollArea, #Surface {{
    background: {BG.name()};
}}
QLabel#Title {{ font-size: 15pt; font-weight: 600; }}
QLabel#Subtle {{ color: {TEXT_SOFT.name()}; }}
QLabel#Section {{ color: {ACCENT.name()}; font-size: 8.5pt; font-weight: 600; }}
QPushButton {{
    background: {RAISED.name()};
    border: 1px solid {BORDER.name()};
    border-radius: 8px;
    padding: 6px 14px;
}}
QPushButton:hover {{ background: {HOVER.name()}; border-color: {BORDER_STRONG.name()}; }}
QPushButton:pressed {{ background: {SURFACE.name()}; }}
QPushButton:disabled {{ color: {TEXT_FAINT.name()}; background: {SURFACE.name()}; border-color: {BORDER.name()}; }}
QPushButton#Primary {{
    color: {ON_ACCENT.name()};
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT.name()}, stop:1 {ACCENT_SOFT.name()});
    font-weight: 600;
    padding: 7px 18px;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f43f5e, stop:1 #fb8a6e);
}}
QPushButton#Primary:pressed {{ background: {ACCENT_DEEP.name()}; }}
QPushButton#Primary:disabled {{ background: #f4c7d0; color: #ffffff; }}
QPushButton#Link {{ background: transparent; border: none; color: {ACCENT.name()}; padding: 6px 2px; font-weight: 600; }}
QPushButton#Link:hover {{ color: {ACCENT_DEEP.name()}; text-decoration: underline; }}
QPushButton#Chip {{
    border-radius: 13px;
    padding: 4px 8px;
    min-width: 24px;
}}
QPushButton#Chip:checked {{ background: {ACCENT.name()}; color: {ON_ACCENT.name()}; border-color: {ACCENT.name()}; }}
QPushButton#Chip:disabled {{ background: {RAISED.name()}; color: {TEXT_FAINT.name()}; }}
QPushButton#Chip[blocked="true"] {{ background: {RAISED.name()}; color: {TEXT_SOFT.name()}; border: 1px dashed {BORDER_STRONG.name()}; }}
QPushButton#Chip[blocked="true"]:hover {{ background: {RAISED.name()}; }}
QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px;
}}
QToolButton:hover {{ background: {RAISED.name()}; border-color: {BORDER.name()}; }}
QToolButton:checked {{ background: rgba(225, 29, 72, 26); border-color: {ACCENT.name()}; }}
QLineEdit, QAbstractSpinBox, QComboBox, QPlainTextEdit {{
    background: {SURFACE.name()};
    border: 1px solid {BORDER.name()};
    border-radius: 7px;
    padding: 4px 8px;
    selection-background-color: {ACCENT.name()};
    selection-color: {ON_ACCENT.name()};
}}
QLineEdit:hover, QAbstractSpinBox:hover, QComboBox:hover {{ border-color: {BORDER_STRONG.name()}; }}
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT.name()}; }}
QLineEdit:disabled, QAbstractSpinBox:disabled {{ color: {TEXT_FAINT.name()}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{_asset('chevron.svg')}"); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE.name()};
    border: 1px solid {BORDER_STRONG.name()};
    outline: 0;
    padding: 4px;
    selection-background-color: {HOVER.name()};
    selection-color: {TEXT.name()};
}}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px; height: 16px;
    background: {SURFACE.name()};
    border: 1px solid {BORDER_STRONG.name()};
}}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {ACCENT.name()}; }}
QCheckBox::indicator:checked {{
    background: {ACCENT.name()}; border-color: {ACCENT.name()}; image: url("{_asset('check.svg')}");
}}
QRadioButton::indicator:checked {{
    border-color: {ACCENT.name()};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                                stop:0 {ACCENT.name()}, stop:0.42 {ACCENT.name()},
                                stop:0.54 {SURFACE.name()}, stop:1 {SURFACE.name()});
}}
QCheckBox:disabled, QRadioButton:disabled {{ color: {TEXT_FAINT.name()}; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER.name()}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT.name()}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {SURFACE.name()}; border: 2px solid {ACCENT.name()};
    width: 14px; height: 14px; margin: -7px 0; border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{ background: {ACCENT.name()}; }}
QListWidget, QTableWidget {{
    background: {SURFACE.name()};
    border: 1px solid {BORDER.name()};
    border-radius: 10px;
    gridline-color: {BORDER.name()};
    outline: 0;
}}
QListWidget::item {{ border-radius: 6px; }}
QListWidget#Recent::item {{ padding: 5px 44px 5px 6px; }}
QListWidget::item:hover, QTableWidget::item:hover {{ background: {RAISED.name()}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: rgba(225, 29, 72, 30); color: {TEXT.name()}; }}
QHeaderView::section {{
    background: {RAISED.name()}; color: {TEXT_SOFT.name()};
    border: none; padding: 5px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {RAISED.name()}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER_STRONG.name()}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {BORDER_STRONG.name()}; border-radius: 5px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {TEXT_FAINT.name()}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {BORDER.name()}; border: none; border-radius: 3px; height: 6px; }}
QProgressBar::chunk {{ background: {ACCENT.name()}; border-radius: 3px; }}
QToolTip {{
    background: {RAISED.name()}; color: {TEXT.name()};
    border: 1px solid {BORDER_STRONG.name()}; padding: 5px 8px; border-radius: 6px;
}}
QMenu {{ background: {SURFACE.name()}; border: 1px solid {BORDER_STRONG.name()}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {HOVER.name()}; color: {TEXT.name()}; }}
QMenu::item:disabled {{ color: {TEXT_FAINT.name()}; }}
QMenu::separator {{ height: 1px; background: {BORDER.name()}; margin: 4px 8px; }}
QMenu::indicator {{ width: 16px; height: 16px; padding-left: 4px; }}
QMenu::indicator:checked {{ image: url("{_asset('menu-check.svg')}"); }}
"""
