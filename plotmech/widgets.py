"""Small reusable Qt controls for the PlotMech desktop."""
import re

from PyQt5.QtCore import QSize, Qt, QLocale
from PyQt5.QtGui import (QColor, QDoubleValidator, QFontDatabase, QIcon,
                         QPainter, QPixmap, QSyntaxHighlighter, QTextCharFormat)
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                             QFormLayout, QHBoxLayout, QLineEdit, QMessageBox,
                             QPlainTextEdit, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from .model import SETTINGS
from .render import BEGIN, END

# A single set of line icons keeps controls legible across desktop themes.
_PATHS = {
    "new": "M5 3h9l5 5v13H5Z M14 3v6h5 M9 14h6m-3 -3v6",
    "open": "M3 19V5h7l2 3h8v3 M3 19l3-8h16l-3 8Z",
    "save": "M4 3h12l4 4v14H4Z M8 3v6h8V3 M8 21v-8h8v8",
    "run": "M6 4l13 8L6 20Z",
    "export": "M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5",
    "settings": "M3 7h3m5 0h10 M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0 M13 17a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0",
    "data": "M3 4h18v16H3Z M3 9h18 M3 14h18 M9 9v11 M15 9v11",
    "code": "M7 6l-5 6 5 6 M17 6l5 6-5 6 M14 4l-4 16",
    "add": "M5 12h14 M12 5v14",
    "path": "M3 18h4l4-12h5 M17 12v9m-4-4.5h8",
    "row": "M3 4h18v5H3z M3 16h7 M17 12v9m-4-4.5h8",
    "more": "M5 11v2 M12 11v2 M19 11v2",
    "logo": "M3 15h4l3-9h5l3 12h3 M3 15h4l3-3h5l3-3h3",
}


def icon(key, color="#334c58"):
    path = _PATHS[key]
    fill = color if key == "run" else "none"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{path}" fill="{fill}" stroke="{color}" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    renderer = QSvgRenderer(svg.encode())
    image = QPixmap(64, 64)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    return QIcon(image)


def button(text, glyph, action, tooltip=None, kind="plain"):
    control = QToolButton()
    control.setObjectName(kind)
    control.setText(text)
    if glyph:
        control.setIcon(icon(glyph, "#ffffff" if kind == "primary" else "#28505a"))
        control.setIconSize(QSize(17, 17))
    control.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly)
    control.setToolTip(tooltip or text)
    control.clicked.connect(lambda: action())
    control.setCursor(Qt.PointingHandCursor)
    return control


def bar(name="strip", margins=(10, 6, 10, 6), spacing=5):
    widget = QWidget()
    widget.setObjectName(name)
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return widget, layout


class TeXHighlight(QSyntaxHighlighter):
    def __init__(self, doc):
        super().__init__(doc)
        self.rules = []
        for pattern, color in [(r"\\(?:[a-zA-Z@]+|.)", "#1259a0"),
                               (r"[{}]", "#a6471b"), (r"(?<!\\)%.*", "#488369")]:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            self.rules.append((re.compile(pattern), fmt))
        self.linked = False

    def highlightBlock(self, text):
        inside = self.linked and (self.previousBlockState() == 1 or text.strip() == BEGIN)
        self.setCurrentBlockState(int(inside and text.strip() != END))
        if inside:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor("#708491"))
            fmt.setBackground(QColor("#f0f5f8"))
            self.setFormat(0, len(text), fmt)
        else:
            for pattern, fmt in self.rules:
                for match in pattern.finditer(text):
                    self.setFormat(match.start(), len(match.group()), fmt)


class SourceEditor(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.syntax = TeXHighlight(self.document())

    def load(self, text, mode):
        self.blockSignals(True)
        self.setReadOnly(mode == "generated")
        self.syntax.linked = mode == "linked"
        if text != self.toPlainText():
            self.setPlainText(text)
        self.syntax.rehighlight()
        self.blockSignals(False)


class SettingsDialog(QDialog):
    def __init__(self, settings, parent):
        super().__init__(parent)
        self.setWindowTitle("Plot settings")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        layout.addLayout(form)
        self.controls = {}
        for key, title, low, high, suffix in [
            ("width", "Width", 0, 200, " cm"), ("height", "Height", 5, 100, " cm"),
            ("font", "Label size", 6, 24, " pt"), ("line", "Level thickness", 0.1, 12, " pt"),
            ("decimals", "Decimal places", 0, 6, "")]:
            spin = QSpinBox() if key == "decimals" else QDoubleSpinBox()
            spin.setRange(low, high)
            if key == "line":
                spin.setSingleStep(0.1)
            if key == "width":
                spin.setSpecialValueText("Automatic")
            spin.setSuffix(suffix)
            self.controls[key] = spin
            form.addRow(title, spin)
        for key, title in [("ymin", "Minimum ΔG"), ("ymax", "Maximum ΔG")]:
            entry = QLineEdit()
            entry.setPlaceholderText("Automatic")
            validator = QDoubleValidator(entry)
            validator.setLocale(QLocale.c())
            entry.setValidator(validator)
            self.controls[key] = entry
            form.addRow(title, entry)
        for key, title in [("labels", "Show state labels"), ("values", "Show energies")]:
            self.controls[key] = QCheckBox(title)
            form.addRow("", self.controls[key])
        self.populate(settings)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.RestoreDefaults)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(lambda: self.populate(SETTINGS))
        layout.addWidget(buttons)

    def populate(self, settings):
        for key, field in self.controls.items():
            value = settings[key]
            if isinstance(field, QCheckBox):
                field.setChecked(value)
            elif isinstance(field, QLineEdit):
                field.setText("" if value is None else str(value))
            else:
                field.setValue(value)

    def accept(self):
        result = {}
        for key, field in self.controls.items():
            if isinstance(field, QCheckBox):
                result[key] = field.isChecked()
            elif isinstance(field, QLineEdit):
                try:
                    result[key] = float(field.text()) if field.text() else None
                except ValueError:
                    QMessageBox.warning(self, "Invalid limit", "Enter a number or leave the field blank.")
                    return
            else:
                result[key] = field.value()
        if 0 < result["width"] < 5:
            QMessageBox.warning(self, "Plot width", "Choose Automatic (0) or a width of at least 5 cm.")
            return
        self.settings = result
        super().accept()
