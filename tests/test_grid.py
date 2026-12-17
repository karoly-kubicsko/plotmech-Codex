"""Exercise real Qt editing, selection and clipboard behaviour without a desktop."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt5.QtCore import QItemSelection, QItemSelectionModel, Qt
    from PyQt5.QtGui import QColor
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QApplication
    from plotmech.grid import Grid
except ModuleNotFoundError as e:
    if e.name != "PyQt5":
        raise
    raise unittest.SkipTest("The Qt grid requires PyQt5") from e


class TestGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.grid = Grid()
        self.grid.show()
        self.app.processEvents()
        self.model = self.grid.model()
        self.changes = QSignalSpy(self.grid.changed)
        self.initial = [["red", "Path 0"], ["", "0.0"], ["", "1.2"]]
        self.grid.set_cells(self.initial)

    def tearDown(self):
        self.grid.close()
        self.grid.deleteLater()
        self.app.processEvents()

    def select(self, r, c, r2=None, c2=None):
        first = self.model.index(r, c)
        self.grid.setCurrentIndex(first)
        if r2 is not None:
            selection = QItemSelection(first, self.model.index(r2, c2))
            self.grid.selectionModel().select(selection, QItemSelectionModel.ClearAndSelect)

    def test_paste_grows_full_pairs_and_rows(self):
        self.select(2, 1)
        self.app.clipboard().setText("1.2\tTS\t3.4\r\n-4.9\tPC\t-8\r\n")
        QTest.keyClick(self.grid, Qt.Key_V, Qt.ControlModifier)
        expected = [["red", "Path 0", "green", "Path 1"], ["", "0.0", "", "0.0"],
                    ["", "1.2", "TS", "3.4"], ["", "-4.9", "PC", "-8"]]
        self.assertEqual(self.grid.cells(), expected)
        self.assertEqual(self.model.index(2, 0).data(), "TS1")
        self.assertEqual(self.model.index(2, 0).data(Qt.EditRole), "")
        QTest.keyClick(self.grid, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(self.grid.cells(), self.initial)
        self.assertEqual(self.model.index(2, 0).data(), "PC")
        QTest.keyClick(self.grid, Qt.Key_Y, Qt.ControlModifier)
        self.assertEqual(self.grid.cells(), expected)
        self.assertEqual(len(self.changes), 3)

    def test_copy_cut_and_paste_selection(self):
        self.select(1, 0, 2, 1)
        QTest.keyClick(self.grid, Qt.Key_X, Qt.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), "\t0.0\r\n\t1.2")
        self.assertEqual(self.grid.cells()[1:], [["", ""], ["", ""]])
        self.grid.paste()
        self.assertEqual(self.grid.cells(), self.initial)
        self.select(1, 1, 2, 1)
        self.app.clipboard().setText("-4.1")
        self.grid.paste()
        self.assertEqual(self.grid.cells()[1:], [["", "-4.1"], ["", "-4.1"]])
        self.grid.set_cells(self.initial)
        self.grid.undo()
        self.assertEqual(self.grid.cells(), self.initial)
        self.assertEqual(len(self.changes), 3)

    def test_append_delete_rows_and_paths(self):
        self.grid.add_path()
        self.assertEqual(self.grid.cells()[0][2:], ["green", "Path 1"])
        self.assertEqual(self.grid.cells()[1][2:], ["", "0.0"])
        self.grid.add_row()
        self.grid.add_row()
        self.select(3, 0, 4, 3)
        self.grid.delete_row()
        self.select(0, 3)
        self.grid.delete_path()
        self.assertEqual(self.grid.cells(), self.initial)
        self.grid.delete_path()
        self.select(1, 1)
        self.grid.delete_row()
        self.assertEqual(self.grid.cells(), self.initial)

    def test_enter_to_grow_and_commit_before_save(self):
        self.select(2, 1)
        QTest.keyClicks(self.grid, "-")
        QTest.keyClicks(self.app.focusWidget(), "2.4")
        QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
        self.assertEqual(self.grid.cells()[2][1], "-2.4")
        self.assertEqual(self.grid.currentIndex(), self.model.index(3, 1))
        QTest.keyClicks(self.grid, "0")
        QTest.keyClicks(self.app.focusWidget(), ".9")
        self.grid.commit()
        self.assertEqual(self.grid.cells()[3][1], "0.9")
        self.grid.undo()
        self.assertEqual(self.grid.cells()[3][1], "")

    def test_removing_first_path_updates_defaults_but_keeps_user_names(self):
        self.grid.add_path()
        self.select(0, 0)
        self.grid.delete_path()
        self.grid.add_path()
        self.assertEqual(self.grid.cells()[0], ["green", "Path 0", "light_cyan", "Path 1"])
        self.model.setData(self.model.index(0, 3), "Alternative")
        self.select(0, 0)
        self.grid.delete_path()
        self.assertEqual(self.grid.cells()[0], ["light_cyan", "Alternative"])

    def test_sheet_load_does_not_emit_changes_from_previous_editor(self):
        self.select(2, 1)
        QTest.keyClicks(self.grid, "7")
        self.grid.set_cells(self.initial)
        self.assertEqual(self.grid.cells(), self.initial)
        self.assertFalse(self.changes)

    def test_swatch_picker_and_undo(self):
        self.select(2, 1)
        with patch("plotmech.grid.QColorDialog.getColor", return_value=QColor("#eaf3ff")):
            self.grid.choose_color()
        self.assertEqual(self.grid.cells()[0][0], "#EAF3FF")
        self.grid.undo()
        self.assertEqual(self.grid.cells(), self.initial)
