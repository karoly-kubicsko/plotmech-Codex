import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QMessageBox
    from plotmech.desktop import Window, REFERENCE, application
except ModuleNotFoundError as e:
    if e.name != "PyQt5":
        raise
    raise unittest.SkipTest("The Qt GUI requires PyQt5") from e


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        self.win = Window(REFERENCE)
        self.win.show()
        self.app.processEvents()
        self.panel = self.win.current

    def tearDown(self):
        self.win.dirty = False
        self.win.close()
        self.win.deleteLater()
        self.app.processEvents()

    def test_source_link_and_detach(self):
        panel = self.panel
        panel.show_source(True)
        self.assertTrue(panel.editor.isReadOnly())
        panel.change_mode(1)
        self.assertFalse(panel.editor.isReadOnly())
        panel.editor.insertPlainText("% user text\n")
        self.assertTrue(self.win.dirty)
        before = panel.editor.toPlainText()
        self.assertTrue(panel.editor.find(r"\Level{black}"))
        panel.editor.insertPlainText("oops")
        self.assertEqual(panel.editor.toPlainText(), before)
        panel.show_source(False)
        model = panel.grid.model()
        model.setData(model.index(2, 1), "8.5")
        panel.show_source(True)
        text = panel.editor.toPlainText()
        self.assertTrue(text.startswith("% user text"))
        self.assertIn(r"\Energy{8.5}", text)
        panel.change_mode(2)
        panel.editor.insertPlainText("% manual\n")
        manual = panel.source()
        panel.show_source(False)
        model.setData(model.index(2, 1), "9.0")
        self.assertEqual(panel.source(), manual)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            panel.change_mode(0)
        self.assertEqual(panel.sheet["mode"], "manual")

    def test_add_switch_duplicate_save_delete_reopen(self):
        w = self.win
        w.add()
        self.assertEqual(w.current.sheet["cells"][1][1], "0.0")
        w.current.grid.add_path()
        w.duplicate()
        w.current.grid.delete_path()
        self.assertEqual(len(w.current.sheet["cells"][0]), 2)
        w.tabs.setCurrentIndex(1)
        self.assertEqual(len(w.current.sheet["cells"][0]), 4)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.delete()
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "test.plotmech"
            with patch("plotmech.desktop.save_path", return_value=file):
                self.assertTrue(w.save(True))
            w.new()
            self.assertEqual(w.tabs.count(), 1)
            w.open(file)
            self.assertEqual(w.tabs.count(), 2)
            self.assertEqual(w.current.sheet["name"], "Reference")
            self.assertFalse(w.dirty)

    def wait(self):
        deadline = time.monotonic() + 30
        while self.win.job or self.win.preview.process:
            QTest.qWait(20)
            self.assertLess(time.monotonic(), deadline)

    @unittest.skipUnless(all(shutil.which(c) for c in ("pdflatex", "pdfinfo", "pdftocairo")), "requires TeX and Poppler")
    def test_compile_preview_and_export(self):
        w = self.win
        with tempfile.TemporaryDirectory() as folder, patch.object(w, "_error") as error:
            w.add()
            with patch("plotmech.desktop.QFileDialog.getExistingDirectory", return_value=folder):
                w.export_all()
                self.wait()
            error.assert_not_called()
            self.assertEqual(len(list(Path(folder).glob("*.pdf"))), 2)
            self.assertIsNotNone(w.preview.canvas.page)
            previous = w.current.pdf
            w.current.show_source(True)
            w.current.change_mode(2)
            w.current.editor.setPlainText(r"\notAValidCommand")
            w.run()
            self.wait()
            error.assert_called_once()
            self.assertEqual(previous, w.current.pdf)
