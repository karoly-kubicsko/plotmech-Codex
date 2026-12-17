"""Qt worksheet with editable colour/label and energy column pairs."""

import csv
import io

from PyQt5.QtCore import (
    QAbstractTableModel, QEvent, QItemSelectionRange, QModelIndex, QSize, Qt, pyqtSignal,
)
from PyQt5.QtGui import QColor, QFont, QKeySequence, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemDelegate, QAbstractItemView, QApplication, QColorDialog,
    QMenu, QStyledItemDelegate, QTableView, QUndoCommand, QUndoStack,
)

from .model import auto_label, column_name, default_color, parse_color


def _extend(rows, height, width):
    """Grow by whole pairs, including defaults for newly created paths."""
    width += width % 2
    previous = len(rows[0]) if rows else 0
    rows.extend([("",) * previous] * (height - len(rows)))
    if width > previous:
        paths = range(previous // 2, width // 2)
        colors = {value.strip().lower() for value in rows[0][::2]}
        header = list(rows[0])
        for path in paths:
            i = path
            while default_color(i).lower() in colors:
                i += 1
                if default_color(i) == default_color(path):
                    break
            header.extend((default_color(i), f"Path {path}"))
            colors.add(default_color(i).lower())
        rows[0] = tuple(header)
        rows[1] += ("", "0.0") * len(paths)
        for i in range(2, len(rows)):
            rows[i] += ("",) * (width - previous)


class _Change(QUndoCommand):
    """Rows are immutable so ordinary cell edits can share unchanged rows."""

    def __init__(self, model, after, target):
        super().__init__()
        selected = model.parent().currentIndex()
        self.model = model
        self.before = model.rows
        self.after = after
        self.previous = (selected.row(), selected.column())
        self.target = target

    def undo(self):
        self.model.replace(self.before, self.previous)

    def redo(self):
        self.model.replace(self.after, self.target)


class _Cells(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []
        self.history = QUndoStack(self)
        self.history.setUndoLimit(100)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() or not self.rows else len(self.rows[0])

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return column_name(section) if orientation == Qt.Horizontal else str(section + 1)

    def flags(self, index):
        return super().flags(index) | Qt.ItemIsEditable

    def data(self, index, role):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        text = self.rows[r][c]
        if role == Qt.EditRole:
            return text
        if role == Qt.DisplayRole:
            if r and not c % 2 and not text.strip() and self.rows[r][c + 1].strip():
                return auto_label(r - 1, self.counts[c // 2])
            return text
        if role == Qt.TextAlignmentRole:
            return Qt.AlignVCenter | (Qt.AlignRight if r and c % 2 else Qt.AlignLeft)
        if role == Qt.ForegroundRole:
            if not r:
                return QColor("#185956")
            return QColor("#80919e" if not text.strip() else "#1e3442")
        if role == Qt.BackgroundRole:
            if not r:
                return QColor("#e6f4f1")
            return QColor("#f8fafc" if c % 2 else "#ffffff")
        if role == Qt.FontRole and not r:
            font = QFont(self.parent().font())
            font.setWeight(QFont.DemiBold)
            return font
        if not r and not c % 2 and role in (Qt.DecorationRole, Qt.ToolTipRole):
            try:
                color = QColor(*parse_color(text))
            except ValueError:
                color = QColor()
            if role == Qt.ToolTipRole:
                name = color.name().upper() if color.isValid() else "Unknown colour"
                return f"{name} · Click the swatch to choose a colour, or type a name, hex or RGB."
            swatch = QPixmap(16, 16)
            swatch.fill(Qt.transparent)
            painter = QPainter(swatch)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QColor(0, 0, 0, 40))
            painter.setBrush(color if color.isValid() else QColor(Qt.white))
            painter.drawEllipse(1, 1, 14, 14)
            if not color.isValid():
                painter.setPen(QColor("#c13139"))
                painter.drawLine(3, 13, 13, 3)
            painter.end()
            return swatch
        if role == Qt.ToolTipRole:
            if not r:
                return "Path name · Enter energies in kcal/mol below, starting at 0.0."
            if not c % 2 and not text:
                return "Automatic state name · Type to override, or clear to restore."
            return text

    def replace(self, rows, target=None, loading=False):
        old_width = self.columnCount()
        reset = loading or len(rows) != self.rowCount() or len(rows[0]) != old_width
        if reset:
            self.beginResetModel()
        self.rows = rows
        self.counts = [
            next((r for r in range(len(rows) - 1, 0, -1) if rows[r][c].strip()), 0)
            for c in range(1, self.columnCount(), 2)
        ]
        if reset:
            self.endResetModel()
            for col in range(old_width, self.columnCount(), 2):
                self.parent().setColumnWidth(col, 114)
        else:
            self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, len(rows[0]) - 1))
        if target is not None:
            r, c = target
            self.parent().setCurrentIndex(self.index(max(0, min(len(rows) - 1, r)),
                                                      max(0, min(len(rows[0]) - 1, c))))
        if not loading:
            self.parent().changed.emit()

    def change(self, rows, target=None):
        if rows != self.rows:
            self.history.push(_Change(self, rows, target))

    def put(self, r, c, block):
        rows = self.rows.copy()
        _extend(rows, r + len(block), c + max(map(len, block)))
        for i, values in enumerate(block, r):
            rows[i] = rows[i][:c] + tuple(values) + rows[i][c + len(values):]
        grew = len(rows) != self.rowCount() or len(rows[0]) != self.columnCount()
        self.change(rows, (r, c) if grew else None)

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        self.put(index.row(), index.column(), [[str(value)]])
        return True


class _Editor(QStyledItemDelegate):
    editor = None

    def createEditor(self, parent, option, index):
        self.editor = super().createEditor(parent, option, index)
        return self.editor

    def destroyEditor(self, editor, index):
        if self.editor is editor:
            self.editor = None
        super().destroyEditor(editor, index)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.parent().commit()
            self.parent().advance(event.modifiers() & Qt.ShiftModifier)
            return True
        return super().eventFilter(obj, event)


class Grid(QTableView):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = _Cells(self)
        self.setModel(self._data)
        self._delegate = _Editor(self)
        self.setItemDelegate(self._delegate)
        self.setSelectionMode(QAbstractItemView.ContiguousSelection)
        self.setMouseTracking(True)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setIconSize(QSize(16, 16))
        self.horizontalHeader().setDefaultSectionSize(72)
        self.horizontalHeader().setMinimumSectionSize(64)
        self.verticalHeader().setDefaultSectionSize(32)
        self.verticalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.verticalHeader().setMinimumWidth(38)
        self.setStyleSheet("""
            QTableView {
                color: #1e3442; background: white; border: 0; font-size: 13px;
                gridline-color: #e2e8ef; selection-background-color: #ccece6;
                selection-color: #064e48; outline: 0;
            }
            QTableView::item { padding: 0 4px; border: 1px solid transparent; }
            QTableView::item:focus { border: 1px solid #096e66; }
            QHeaderView { background: #f1f5f8; }
            QHeaderView::section, QTableCornerButton::section {
                color: #566a7a; background: #f1f5f8; border: 0;
                border-right: 1px solid #dfe6ec; border-bottom: 1px solid #dfe6ec;
                padding: 5px 3px; font-size: 12px;
            }
            QHeaderView::section:checked { color: #096e66; background: #d7efea; }
            QLineEdit { color: #1e3442; background: white; border: 2px solid #096e66; padding: 0 4px; font-size: 13px; }
        """)
        for header in (self.horizontalHeader(), self.verticalHeader()):
            header.setContextMenuPolicy(Qt.CustomContextMenu)
            header.customContextMenuRequested.connect(self._header_menu)
        self.set_cells([])

    def set_cells(self, cells):
        if self._delegate.editor is not None:
            self.closeEditor(self._delegate.editor, QAbstractItemDelegate.RevertModelCache)
        width = max((len(row) for row in cells), default=0)
        rows = [tuple(row) + ("",) * (width - len(row)) for row in cells]
        _extend(rows, max(len(rows), 2), max(width, 2))
        self._data.history.clear()
        self._data.replace(rows, (1, 1), loading=True)
        self.scrollToTop()

    def cells(self):
        return [list(row) for row in self._data.rows]

    def commit(self):
        editor = self._delegate.editor
        if editor is not None:
            self.commitData(editor)
            self.closeEditor(editor, QAbstractItemDelegate.NoHint)

    def undo(self):
        self.commit()
        self._data.history.undo()

    def redo(self):
        self.commit()
        self._data.history.redo()

    def add_path(self):
        self.commit()
        rows = self._data.rows.copy()
        c = self._data.columnCount()
        _extend(rows, len(rows), c + 2)
        self._data.change(rows, (0, c))
        self.setFocus()

    def add_row(self):
        self._insert(len(self._data.rows))

    def _insert(self, row):
        self.commit()
        rows = self._data.rows.copy()
        rows.insert(row, ("",) * self._data.columnCount())
        self._data.change(rows, (row, self.currentIndex().column()))
        self.setFocus()

    def _bounds(self):
        ranges = self.selectionModel().selection()
        if ranges:
            return QItemSelectionRange(ranges.first())
        return None

    def delete_row(self):
        self.commit()
        area = self._bounds()
        if area is not None and area.top() >= 2:
            rows = self._data.rows.copy()
            del rows[area.top():area.bottom() + 1]
            self._data.change(rows, (area.top(), area.left()))

    def delete_path(self):
        self.commit()
        area = self._bounds()
        if area is not None:
            left, right = area.left() // 2 * 2, (area.right() // 2 + 1) * 2
            if right - left < self._data.columnCount():
                rows = [row[:left] + row[right:] for row in self._data.rows]
                # The plot uses column order for subscripts. Keep only the
                # generated headers in sync, leaving custom names unchanged.
                header = list(rows[0])
                for col in range(left + 1, len(header), 2):
                    if header[col] == f"Path {(col + right - left) // 2}":
                        header[col] = f"Path {col // 2}"
                rows[0] = tuple(header)
                self._data.change(rows, (area.top(), left))

    def clear_cells(self):
        self.commit()
        area = self._bounds()
        if area is not None:
            self._data.put(area.top(), area.left(), [[""] * area.width()] * area.height())

    def copy(self):
        self.commit()
        area = self._bounds()
        if area is None:
            return
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, dialect="excel-tab")
        for row in self._data.rows[area.top():area.bottom() + 1]:
            writer.writerow(row[area.left():area.right() + 1])
        QApplication.clipboard().setText(buffer.getvalue().removesuffix("\r\n"))

    def cut(self):
        self.copy()
        self.clear_cells()

    def paste(self):
        self.commit()
        text = QApplication.clipboard().text()
        if not text:
            return
        try:
            reader = csv.reader(io.StringIO(text, newline=""), dialect="excel-tab", strict=True)
            block = [row or [""] for row in reader]
        except csv.Error:
            # A pasted plain-text label can contain unmatched quotation marks.
            block = [line.split("\t") for line in text.splitlines()]
        area = self._bounds()
        if area is not None:
            r, c = area.top(), area.left()
            if len(block) == len(block[0]) == 1:
                block = [block[0] * area.width()] * area.height()
        else:
            r, c = max(self.currentIndex().row(), 0), max(self.currentIndex().column(), 0)
        self._data.put(r, c, block)

    def choose_color(self):
        self.commit()
        col = max(0, self.currentIndex().column()) // 2 * 2
        try:
            initial = QColor(*parse_color(self._data.rows[0][col]))
        except ValueError:
            initial = QColor("#096e66")
        color = QColorDialog.getColor(initial, self, "Path colour")
        if color.isValid():
            self._data.put(0, col, [[color.name().upper()]])

    def advance(self, up):
        i = self.currentIndex()
        row = max(0, i.row() + (-1 if up else 1))
        if row >= self._data.rowCount():
            self.add_row()
        else:
            self.setCurrentIndex(self._data.index(row, i.column()))

    def keyPressEvent(self, event):
        for shortcut, callback in (
                (QKeySequence.Copy, self.copy), (QKeySequence.Cut, self.cut),
                (QKeySequence.Paste, self.paste), (QKeySequence.Undo, self.undo),
                (QKeySequence.Redo, self.redo)):
            if event.matches(shortcut):
                callback()
                return
        if event.key() == Qt.Key_Y and event.modifiers() == Qt.ControlModifier:
            self.redo()
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.clear_cells()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.advance(event.modifiers() & Qt.ShiftModifier)
        else:
            super().keyPressEvent(event)

    def _on_swatch(self, event):
        index = self.indexAt(event.pos())
        return (index.row() == 0 and index.column() % 2 == 0
                and event.x() - self.visualRect(index).left() < 26)

    def mouseMoveEvent(self, event):
        self.viewport().setCursor(Qt.PointingHandCursor if self._on_swatch(event) else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._on_swatch(event):
            self.setCurrentIndex(self.indexAt(event.pos()))
            self.choose_color()
            return
        super().mousePressEvent(event)

    def _header_menu(self, pos):
        header = self.sender()
        section = header.logicalIndexAt(pos)
        if section >= 0:
            if header is self.horizontalHeader():
                self.selectColumn(section)
            else:
                self.selectRow(section)
            self._menu(header.mapToGlobal(pos))

    def contextMenuEvent(self, event):
        index = self.indexAt(event.pos())
        if index.isValid() and not self.selectionModel().isSelected(index):
            self.setCurrentIndex(index)
        self._menu(event.globalPos())

    def _menu(self, pos):
        area = self._bounds()
        if area is None:
            return
        menu = QMenu(self)
        menu.addAction("Copy", self.copy)
        menu.addAction("Cut", self.cut)
        menu.addAction("Paste", self.paste)
        menu.addAction("Clear cells", self.clear_cells)
        menu.addSeparator()
        menu.addAction("Insert row below", lambda: self._insert(max(area.bottom() + 1, 2)))
        menu.addAction("Delete selected rows", self.delete_row).setEnabled(area.top() >= 2)
        menu.addSeparator()
        menu.addAction("Choose path colour…", self.choose_color)
        menu.addAction("Add path", self.add_path)
        all_paths = area.left() < 2 and area.right() >= self._data.columnCount() - 2
        menu.addAction("Delete selected paths", self.delete_path).setEnabled(not all_paths)
        menu.exec_(pos)
        menu.deleteLater()
