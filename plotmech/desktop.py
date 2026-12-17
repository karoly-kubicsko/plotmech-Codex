"""Linux desktop entry point."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from PyQt5.QtCore import QThread, QTimer, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPalette
from PyQt5.QtWidgets import (QApplication, QFileDialog, QInputDialog, QLabel, QMainWindow,
                             QMenu, QMessageBox, QSplitter, QStackedWidget, QTabBar,
                             QVBoxLayout, QWidget)

from .model import new_sheet, read_book
from .preview import Preview
from .render import atomic_write, compile_pdf
from .sheet import SheetPanel
from .widgets import SettingsDialog, bar, button, icon

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT.parent / "examples" / "Reference.plotmech"
PROJECT = "PlotMech workbook (*.plotmech)"


def basename(name):
    return re.sub(r'[/\\:*?"<>|\x00-\x1f]', "_", name).strip(" .")[:80] or "Profile"


def save_path(parent, title, initial, file_filter, suffix):
    dialog = QFileDialog(parent, title, str(initial), file_filter)
    dialog.setAcceptMode(QFileDialog.AcceptSave)
    dialog.setDefaultSuffix(suffix)
    if dialog.exec_():
        return Path(dialog.selectedFiles()[0])


class RenderJob(QThread):
    """Compile a snapshot. The user can keep editing while pdfLaTeX runs."""
    def __init__(self, jobs):
        super().__init__()
        self.jobs = jobs
        self.results = []
        self.error = ""

    def run(self):
        for panel, revision, name, source, output in self.jobs:
            try:
                self.results.append((panel, revision, compile_pdf(source), output))
            except (ValueError, OSError) as exc:
                self.error = f"{name}\n{exc}"
                return
        # Don't write any PDFs if one of the sheets failed to compile.
        for _, _, pdf, output in self.results:
            if output:
                try:
                    atomic_write(output, pdf)
                except OSError as exc:
                    self.error = str(exc)
                    return


class Window(QMainWindow):
    def __init__(self, path=None):
        super().__init__()
        self.path = self.job = None
        self.dirty = False
        self.setWindowIcon(QIcon(str(ROOT / "plotmech.svg")))
        self.resize(1340, 780)
        main = QWidget()
        main.setObjectName("main")
        self.setCentralWidget(main)
        layout = QVBoxLayout(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        tools, row = bar("header", (15, 10, 15, 10), 6)
        logo = QLabel()
        logo.setPixmap(icon("logo", "#096e66").pixmap(30, 30))
        row.addWidget(logo)
        title = QLabel("PlotMech")
        title.setObjectName("brand")
        row.addWidget(title)
        row.addWidget(button("New", "new", self.new, "New workbook (Ctrl+N)"))
        row.addWidget(button("Open", "open", self.open, "Open workbook (Ctrl+O)"))
        row.addWidget(button("Save", "save", self.save, "Save workbook (Ctrl+S)"))
        row.addStretch()
        row.addWidget(button("Plot settings", "settings", self.settings))
        self.export_button = button("Export PDF", "export", self.export_pdf, "Export current sheet (Ctrl+E)", "outline")
        row.addWidget(self.export_button)
        self.run_button = button("Run", "run", self.run, "Run pdfLaTeX (Ctrl+Enter)", "primary")
        row.addWidget(self.run_button)
        layout.addWidget(tools)
        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(3)
        layout.addWidget(splitter, 1)
        self.pages = QStackedWidget()
        self.pages.setMinimumWidth(390)
        self.preview = Preview()
        self.preview.setMinimumWidth(350)
        splitter.addWidget(self.pages)
        splitter.addWidget(self.preview)
        splitter.setSizes([680, 655])
        line, row = bar("sheets", (8, 3, 8, 3))
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideRight)
        self.tabs.currentChanged.connect(self._activate)
        self.tabs.tabBarDoubleClicked.connect(self.rename)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.sheet_menu)
        row.addWidget(self.tabs)
        row.addWidget(button("", "add", self.add, "New sheet (Ctrl+Shift+N)"))
        row.addWidget(button("", "more", self.sheet_menu, "Sheet actions"))
        row.addStretch()
        self.info = QLabel()
        row.addWidget(self.info)
        layout.addWidget(line)
        self._menu()
        self.statusBar().setSizeGripEnabled(False)
        if path:
            self._load([new_sheet()])
            self.open(path)
        else:
            # Only the built-in, generated example is plotted automatically.
            self._load(read_book(REFERENCE))
            if self.current.sheet["mode"] == "generated":
                QTimer.singleShot(0, self.run)

    @property
    def current(self):
        return self.pages.currentWidget()

    def panels(self):
        return [self.pages.widget(i) for i in range(self.pages.count())]

    def _menu(self):
        file = self.menuBar().addMenu("&File")
        file.addAction("New workbook", self.new, "Ctrl+N")
        file.addAction("Open…", self.open, "Ctrl+O")
        file.addAction("Save", self.save, "Ctrl+S")
        file.addAction("Save as…", lambda: self.save(True), "Ctrl+Shift+S")
        file.addSeparator()
        file.addAction("Export PDF…", self.export_pdf, "Ctrl+E")
        file.addAction("Export LaTeX…", self.export_tex, "Ctrl+Shift+E")
        file.addAction("Export all sheets as PDFs…", self.export_all)
        file.addSeparator()
        file.addAction("Quit", self.close, "Ctrl+Q")
        edit = self.menuBar().addMenu("&Edit")
        for label, method in [("Undo", "undo"), ("Redo", "redo"), ("Copy", "copy"), ("Paste", "paste")]:
            edit.addAction(label, lambda checked=False, m=method: getattr(self.current.stack.currentWidget(), m)())
        sheets = self.menuBar().addMenu("&Sheet")
        sheets.addAction("New sheet", self.add, "Ctrl+Shift+N")
        sheets.addAction("Insert example", self.example)
        self._sheet_actions(sheets)
        sheets.addSeparator()
        sheets.addAction("Add path", lambda: self.current.grid.add_path())
        sheets.addAction("Add row", lambda: self.current.grid.add_row())
        sheets.addAction("Choose path colour…", lambda: self.current.grid.choose_color())
        plot = self.menuBar().addMenu("&Plot")
        plot.addAction("Show data", lambda: self.current.show_source(False), "Ctrl+1")
        plot.addAction("Show LaTeX", lambda: self.current.show_source(True), "Ctrl+2")
        plot.addAction("Settings…", self.settings)
        action = plot.addAction("Run", self.run)
        action.setShortcuts(["Ctrl+Return", "Ctrl+Enter", "F5"])
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction("Using PlotMech", self.help, "F1")

    def help(self):
        QMessageBox.information(self, "Using PlotMech",
            "Use one pair of columns per path. Put a colour in A1 (blue, #1973AC or 25,115,172) "
            "and energies in B2 downward, starting at 0.0 kcal/mol. Override automatic labels in A2 downward. "
            "Repeat in C/D, E/F and so on. Paste a rectangular selection directly from Excel.\n\n"
            "Run (Ctrl+Enter) to refresh the PDF. Export the active sheet or use File to export all sheets. "
            "Switch to LaTeX (Ctrl+2) to edit the linked template or detach a manual copy.\n\n"
            "Compile custom LaTeX only from trusted sources. PlotMech uses local pdfLaTeX.")

    def _sheet_actions(self, menu):
        menu.addAction("Rename…", lambda: self.rename())
        menu.addAction("Duplicate", self.duplicate)
        menu.addAction("Delete…", self.delete)

    def sheet_menu(self, point=None):
        if point is not None:
            index = self.tabs.tabAt(point)
            if index >= 0:
                self.tabs.setCurrentIndex(index)
        else:
            point = self.tabs.tabRect(self.tabs.currentIndex()).topRight()
        menu = QMenu(self)
        self._sheet_actions(menu)
        menu.exec_(self.tabs.mapToGlobal(point))

    def _load(self, sheets, path=None):
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for panel in self.panels():
            self.pages.removeWidget(panel)
            panel.deleteLater()
        for sheet in sheets:
            self._insert(sheet)
        self.tabs.setCurrentIndex(0)
        self.tabs.blockSignals(False)
        self.path = path
        self._dirty(False)
        self._activate(0)

    def _insert(self, sheet):
        panel = SheetPanel(sheet)
        panel.modified.connect(self._modified)
        panel.notice.connect(lambda text: self.statusBar().showMessage(text, 5000))
        self.pages.addWidget(panel)
        self.tabs.setCurrentIndex(self.tabs.addTab(sheet["name"]))

    def _activate(self, index):
        if index < 0:
            return
        self.pages.setCurrentIndex(index)
        self.preview.set_pdf(self.current.pdf)
        self._status()
        self.current.stack.currentWidget().setFocus()

    def _status(self):
        panel = self.current
        count = len(panel.sheet["cells"][0]) // 2
        self.info.setText(f"{count} path{'s' if count != 1 else ''}   ·   kcal/mol   ")
        if self.job:
            message = "Running pdfLaTeX…"
        elif not panel.pdf:
            message = "Ready   ·   Run to generate a PDF"
        elif panel.version != panel.pdf_version:
            message = "Previous PDF   ·   Run to refresh"
        else:
            message = "PDF up to date"
        self.statusBar().showMessage(message)

    def _dirty(self, value):
        self.dirty = value
        name = self.path.name if self.path else "Untitled"
        self.setWindowTitle(f"{name}{' *' if value else ''} — PlotMech")

    def _modified(self):
        self._dirty(True)
        self._status()

    def _unique(self, stem):
        used = {panel.sheet["name"] for panel in self.panels()}
        index, name = 1, stem
        while name in used:
            index += 1
            name = f"{stem} {index}"
        return name

    def add(self):
        name = self._unique(f"Sheet {self.tabs.count()+1}")
        self._insert(new_sheet(name))
        self._modified()

    def example(self):
        sheet = read_book(REFERENCE)[0]
        sheet["name"] = self._unique(sheet["name"])
        self._insert(sheet)
        self._modified()

    def duplicate(self):
        self.current.grid.commit()
        sheet = deepcopy(self.current.sheet)
        sheet["name"] = self._unique(sheet["name"] + " copy")
        self._insert(sheet)
        self._modified()

    def rename(self, index=None):
        if index is None:
            index = self.tabs.currentIndex()
        if index < 0:
            return
        panel = self.pages.widget(index)
        name, ok = QInputDialog.getText(self, "Rename sheet", "Sheet name", text=panel.sheet["name"])
        name = name.strip()
        if ok and name and name != panel.sheet["name"]:
            if self._unique(name) != name:
                self._error("That sheet name is already in use.")
                return
            panel.sheet["name"] = name
            self.tabs.setTabText(index, name)
            self._modified()

    def delete(self):
        if self._busy():
            return
        if self.tabs.count() == 1:
            self._error("Keep at least one worksheet in the workbook.")
            return
        if QMessageBox.question(self, "Delete sheet", "Delete this worksheet and its LaTeX?",
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Yes:
            panel = self.current
            index = self.tabs.currentIndex()
            self.pages.removeWidget(panel)
            self.tabs.removeTab(index)
            panel.deleteLater()
            self._modified()

    def _busy(self):
        if self.job:
            self.statusBar().showMessage("Wait for the current PDF build to finish.")
            return True
        return False

    def _can_replace(self):
        if self._busy():
            return False
        self.current.grid.commit()
        if not self.dirty:
            return True
        answer = QMessageBox.question(self, "Unsaved workbook", "Save changes to this workbook?",
                                      QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return answer == QMessageBox.Discard or (answer == QMessageBox.Save and self.save())

    def closeEvent(self, event):
        if not self._can_replace():
            event.ignore()

    def new(self):
        if self._can_replace():
            self._load([new_sheet()])

    def open(self, path=None):
        if not self._can_replace():
            return
        if not path:
            path = QFileDialog.getOpenFileName(self, "Open workbook", "", PROJECT)[0]
        if path:
            try:
                self._load(read_book(path), Path(path))
            except (ValueError, OSError, ArithmeticError) as exc:
                self._error(str(exc))

    def save(self, save_as=False):
        self.current.grid.commit()
        path = self.path
        if save_as or not path:
            path = save_path(self, "Save workbook", path or "Untitled.plotmech", PROJECT, "plotmech")
        if not path:
            return False
        try:
            data = {"version": 1, "sheets": [p.sheet for p in self.panels()]}
            atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8"))
            self.path = path
            self._dirty(False)
            return True
        except (ValueError, OSError) as exc:
            self._error(str(exc))
            return False

    def settings(self):
        if self.current.sheet["mode"] == "manual":
            self._error("Plot settings apply to generated and linked documents. This sheet is in Manual mode.")
            return
        dialog = SettingsDialog(self.current.sheet["settings"], self)
        if dialog.exec_():
            self.current.sheet["settings"] = dialog.settings
            self.current.invalidate()
            if self.current.stack.currentIndex():
                self.current.show_source(True)

    def _error(self, text):
        box = QMessageBox(QMessageBox.Warning, "PlotMech", "")
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.exec_()

    def export_tex(self):
        try:
            text = self.current.source()
            path = save_path(self, "Export LaTeX", basename(self.current.sheet["name"]) + ".tex",
                             "LaTeX document (*.tex)", "tex")
            if path:
                atomic_write(path, text.encode("utf-8"))
        except (ValueError, OSError, ArithmeticError) as exc:
            self._error(str(exc))

    def export_pdf(self):
        if self._busy():
            return
        path = save_path(self, "Export PDF", basename(self.current.sheet["name"]) + ".pdf",
                         "PDF document (*.pdf)", "pdf")
        if path:
            self._render([(self.current, path)])

    def export_all(self):
        if self._busy():
            return
        folder = QFileDialog.getExistingDirectory(self, "Export one PDF per sheet")
        if not folder:
            return
        jobs = [(p, Path(folder) / f"{i:02} - {basename(p.sheet['name'])}.pdf")
                for i, p in enumerate(self.panels(), start=1)]
        if any(path.exists() for _, path in jobs):
            if QMessageBox.question(self, "Existing files", "Replace existing PDFs with matching names?",
                                    QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
                return
        self._render(jobs)

    def run(self):
        self._render([(self.current, None)])

    def _render(self, pairs):
        if self._busy():
            return
        jobs = []
        for panel, output in pairs:
            try:
                source = panel.source()
            except (ValueError, OSError, ArithmeticError) as exc:
                self._error(f"{panel.sheet['name']}\n{exc}")
                return
            jobs.append((panel, panel.version, panel.sheet["name"], source, output))
        self.job = RenderJob(jobs)
        self.job.finished.connect(self._finished)
        self.run_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self._status()
        self.job.start()

    def _finished(self):
        job, self.job = self.job, None
        self.run_button.setEnabled(True)
        self.export_button.setEnabled(True)
        for panel, version, pdf, _ in job.results:
            panel.pdf, panel.pdf_version = pdf, version
            if panel is self.current:
                self.preview.set_pdf(pdf)
        self._status()
        if job.error:
            self._error(job.error)
        elif job.results[0][-1]:
            self.statusBar().showMessage(f"Exported {len(job.results)} PDF file(s)", 5000)
        job.deleteLater()


def application():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv)
    app.setApplicationName("PlotMech")
    app.setStyle("Fusion")
    palette = app.style().standardPalette()
    palette.setColor(QPalette.Highlight, QColor("#096e66"))
    palette.setColor(QPalette.WindowText, QColor("#243e4d"))
    app.setPalette(palette)
    app.setFont(QFont("Open Sans", 10))
    app.setStyleSheet((ROOT / "style.qss").read_text())
    return app


def main():
    app = application()
    window = Window(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
