"""One Linux worksheet. Keep edit history, source and the last good preview per sheet."""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QLabel, QMessageBox, QStackedWidget,
                             QVBoxLayout, QWidget)

from .grid import Grid
from .render import source_for, split_source
from .widgets import SourceEditor, bar, button

MODES = ("generated", "linked", "manual")
HINTS = {
    "generated": "Read-only. Choose Linked to edit the template or Manual to edit everything.",
    "linked": "Edit around the shaded block. Sheet data refreshes on Run.",
    "manual": "Detached from the sheet. Run compiles this exact text.",
}


class SheetPanel(QWidget):
    modified = pyqtSignal()
    notice = pyqtSignal(str)

    def __init__(self, sheet):
        super().__init__()
        self.sheet = sheet
        self.pdf = None
        self.version = 0
        self.pdf_version = -1
        self.editor = SourceEditor()
        self.editor.textChanged.connect(self._edited)
        self.grid = Grid()
        self.grid.set_cells(sheet["cells"])
        self.grid.changed.connect(self._cell_changed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        tools, row = bar()
        self.data_button = button("Data", "data", lambda: self.show_source(False), kind="tab")
        self.code_button = button("LaTeX", "code", lambda: self.show_source(True), kind="tab")
        for control in (self.data_button, self.code_button):
            control.setCheckable(True)
            row.addWidget(control)
        row.addStretch()
        self.add_row = button("Row", "row", self.grid.add_row, "Add a level")
        self.add_path = button("Path", "path", self.grid.add_path, "Add a pathway")
        row.addWidget(self.add_row)
        row.addWidget(self.add_path)
        self.mode = QComboBox()
        self.mode.addItems(["Generated", "Linked", "Manual"])
        self.mode.setCurrentIndex(MODES.index(sheet["mode"]))
        self.mode.activated.connect(self.change_mode)
        row.addWidget(self.mode)
        layout.addWidget(tools)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.grid)
        self.stack.addWidget(self.editor)
        layout.addWidget(self.stack, 1)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.PlainText)
        layout.addWidget(self.hint)
        self.show_source(False)

    def _cell_changed(self):
        self.sheet["cells"] = self.grid.cells()
        if self.sheet["mode"] == "manual":
            self.modified.emit()
        else:
            self.invalidate()
            if self.stack.currentIndex():
                self.show_source(True)

    def invalidate(self):
        self.version += 1
        self.modified.emit()

    def _edited(self):
        text = self.editor.toPlainText()
        if self.sheet["mode"] == "linked":
            try:
                allowed = split_source(text)[1] == split_source(self.sheet["source"])[1]
            except ValueError:
                allowed = False
            if not allowed:
                self.editor.blockSignals(True)
                self.editor.undo()
                if self.editor.toPlainText() != self.sheet["source"]:
                    self.editor.setPlainText(self.sheet["source"])
                self.editor.blockSignals(False)
                self.notice.emit("The sheet owns the shaded section. Switch to Manual to edit it.")
                return
        self.sheet["source"] = text
        self.invalidate()

    def source(self):
        self.grid.commit()
        text = source_for(self.sheet)
        if self.sheet["mode"] == "linked":
            self.sheet["source"] = text
        return text

    def show_source(self, enabled):
        self.grid.commit()
        self.stack.setCurrentIndex(int(enabled))
        self.data_button.setChecked(not enabled)
        self.code_button.setChecked(enabled)
        self.mode.setVisible(enabled)
        self.add_row.setVisible(not enabled)
        self.add_path.setVisible(not enabled)
        if enabled:
            mode = self.sheet["mode"]
            self.hint.setText(HINTS[mode])
            try:
                text = self.source()
            except ValueError as exc:
                text = self.sheet["source"]
                self.hint.setText(str(exc))
            self.editor.load(text, mode)
            self.editor.setFocus()
        else:
            self.hint.setText("Manual LaTeX is detached. Changes here will not affect the PDF."
                              if self.sheet["mode"] == "manual" else
                              "Row 1 sets colours and path names. Enter ΔG in kcal/mol below each path. "
                              "Grey labels are automatic.")
            self.grid.setFocus()

    def change_mode(self, index):
        previous = self.sheet["mode"]
        self.mode.setCurrentIndex(MODES.index(previous))
        new = MODES[index]
        if new == previous:
            return
        if new == "generated" or (previous == "manual" and new == "linked"):
            warning = ("Discard the custom LaTeX and regenerate from the sheet?"
                       if new == "generated" else
                       "Replace the marked data section with the current sheet?")
            if QMessageBox.question(self, "Change source mode", warning,
                                    QMessageBox.Yes | QMessageBox.Cancel,
                                    QMessageBox.Cancel) != QMessageBox.Yes:
                return
        try:
            if new == "generated":
                text = ""
            elif new == "manual" and previous == "linked":
                text = self.editor.toPlainText()
            elif previous == "manual":
                text = source_for({**self.sheet, "mode": "linked"})
            else:
                text = self.source()
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot change mode", str(exc))
            return
        self.mode.setCurrentIndex(index)
        self.sheet.update(mode=new, source=text)
        self.invalidate()
        self.show_source(True)
