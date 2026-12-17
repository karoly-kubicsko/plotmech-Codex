"""Small PDF viewer for Linux using Poppler's command line utilities."""
import re

from PyQt5.QtCore import QProcess, QTimer, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QTransform
from PyQt5.QtWidgets import (
    QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QStackedLayout,
    QToolButton, QVBoxLayout, QWidget,
)


class _Placeholder(QLabel):
    """The first few steps of a profile, drawn at display resolution."""

    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setContentsMargins(15, 72, 15, 0)
        self.setObjectName("previewMessage")

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2 - 15)
        steps = [(-48, 1), (-21, -16), (6, 14), (33, 6)]
        for i, (x, y) in enumerate(steps):
            if i:
                a, b = steps[i - 1]
                p.setPen(QPen(QColor("#489d95"), 1.5, Qt.DashLine))
                p.drawLine(a + 15, b, x, y)
            p.setPen(QPen(QColor("#096e66" if i else "#435562"), 3,
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(x, y, x + 15, y)


class _Canvas(QGraphicsView):
    """Scale a single bounded page image locally during resizing and zoom."""

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setBackgroundBrush(QColor("#e9eef2"))
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setMinimumSize(100, 100)
        self.zoom = 1.0  # Relative to the full page at fit.
        self.page = None
        self.images = []

    def display(self, pixmap):
        self.scene().clear()
        # QGraphicsView's bilinear filter alone loses thin lines when many
        # source pixels map to a single screen pixel. Pre-filter at half sizes.
        self.images = [pixmap]
        while max(pixmap.width(), pixmap.height()) > 300 and min(pixmap.width(), pixmap.height()) > 1:
            pixmap = pixmap.scaled(pixmap.size() / 2, Qt.IgnoreAspectRatio,
                                   Qt.SmoothTransformation)
            self.images.append(pixmap)
        self.page = self.scene().addPixmap(self.images[0])
        self.page.setTransformationMode(Qt.SmoothTransformation)
        self.setSceneRect(self.page.boundingRect())
        self.rescale()
        self.centerOn(self.sceneRect().center())

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        if self.page:
            paper = self.sceneRect()
            pixel = 1 / self.transform().m11()
            for i in range(1, 7):
                d = i * pixel
                painter.fillRect(paper.adjusted(-d, -d / 2, d, d * 1.5),
                                 QColor(27, 44, 64, 8))
            painter.fillRect(paper, Qt.white)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.rescale()

    def rescale(self):
        if self.page:
            size = self.maximumViewportSize()
            fit = min((size.width() - 40) / self.sceneRect().width(),
                      (size.height() - 40) / self.sceneRect().height())
            scale = self.zoom * max(0.001, fit)
            image = self.images[0]
            for candidate in self.images[1:]:
                if candidate.width() < scale * self.sceneRect().width() * self.devicePixelRatioF():
                    break
                image = candidate
            self.page.setPixmap(image)
            self.page.setTransform(QTransform.fromScale(
                self.sceneRect().width() / image.width(),
                self.sceneRect().height() / image.height()))
            self.setTransform(QTransform.fromScale(scale, scale))


class Preview(QWidget):
    """Asynchronously render PDF bytes. Call set_pdf(None) to reset."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pdfPreview")
        self.setStyleSheet("""
            QWidget#previewBar { background: white; border-bottom: 1px solid #d5dfe6; }
            QWidget#previewBar QLabel { background: transparent; color: #334655; }
            QWidget#previewBar QToolButton {
                color: #334655; background: transparent; border: 0;
                padding: 3px 6px; border-radius: 5px;
            }
            QWidget#previewBar QToolButton:hover { background: #e9eef2; }
            QWidget#previewBar QToolButton:pressed { background: #d7e9e9; }
            QWidget#previewBar QToolButton:disabled { color: #a4b0ba; }
            QLabel#previewMessage { background: #e9eef2; color: #536978; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("previewBar")
        bar.setMinimumHeight(49)
        toolbar = QHBoxLayout(bar)
        toolbar.setContentsMargins(12, 6, 8, 6)
        toolbar.setSpacing(3)
        title = QLabel("PDF preview")
        font = title.font()
        font.setWeight(QFont.DemiBold)
        title.setFont(font)
        toolbar.addWidget(title)
        toolbar.addStretch()
        layout.addWidget(bar)

        def button(text, tip, action):
            control = QToolButton()
            control.setText(text)
            control.setToolTip(tip)
            control.setAccessibleName(tip)
            control.clicked.connect(action)
            toolbar.addWidget(control)
            return control

        self.back = button("‹", "Previous page", lambda: self._show(self.number - 1))
        self.page_text = QLabel()
        toolbar.addWidget(self.page_text)
        self.forward = button("›", "Next page", lambda: self._show(self.number + 1))
        self.minus = button("−", "Zoom out", lambda: self._scale(self.canvas.zoom / 1.25))
        self.fit = button("Fit", "Fit page to pane", lambda: self._scale(1))
        self.fit.setMinimumWidth(54)
        self.plus = button("+", "Zoom in", lambda: self._scale(self.canvas.zoom * 1.25))

        self.stack = QStackedLayout()
        layout.addLayout(self.stack)
        self.message = _Placeholder()
        self.canvas = _Canvas()
        self.stack.addWidget(self.message)
        self.stack.addWidget(self.canvas)
        self.data = self.process = None
        self.number = self.count = 1
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(lambda: self._error("PDF preview timed out."))
        self.set_pdf(None)

    def _scale(self, zoom):
        self.canvas.zoom = min(8, max(.25, zoom))
        self.canvas.rescale()
        self.fit.setText("Fit" if abs(zoom - 1) < .001 else f"{self.canvas.zoom:.0%}")
        self.minus.setEnabled(bool(self.data) and zoom > .25)
        self.fit.setEnabled(bool(self.data))
        self.plus.setEnabled(bool(self.data) and zoom < 8)

    def _cancel(self):
        self.timeout.stop()
        proc, self.process = self.process, None
        if proc:
            proc.kill()
            proc.deleteLater()

    def _error(self, text):
        self._cancel()
        self.message.setText(text)
        self.stack.setCurrentWidget(self.message)

    def _run(self, program, args, callback):
        # Each request owns a process so late replies cannot replace a newer PDF.
        self._cancel()
        proc = self.process = QProcess(self)

        def done(code, status):
            if self.process is not proc:
                return
            self.timeout.stop()
            self.process = None
            proc.deleteLater()
            if code or status != QProcess.NormalExit:
                self._error("Could not display this PDF.")
            else:
                callback(bytes(proc.readAllStandardOutput()))

        def failed(reason):
            if self.process is proc and reason == QProcess.FailedToStart:
                self._error(f"Install poppler-utils to preview PDFs ({program} missing).")

        proc.finished.connect(done)
        proc.errorOccurred.connect(failed)
        self.timeout.start(20000)
        proc.start(program, args)
        proc.write(self.data)
        proc.closeWriteChannel()

    def set_pdf(self, data):
        self._cancel()
        self.data = data
        self.stack.setCurrentWidget(self.message)
        for widget in (self.back, self.page_text, self.forward):
            widget.hide()
        if not data:
            self.number = self.count = 1
            self._scale(1)
            self.canvas.page = None
            self.canvas.images.clear()
            self.canvas.scene().clear()
            self.message.setText("Run to preview your profile")
            return
        self.message.setText("Preparing preview…")
        self._scale(self.canvas.zoom)
        self._run("pdfinfo", ["-"], self._metadata)

    def _metadata(self, info):
        match = re.search(rb"^Pages:\s*(\d+)", info, re.M)
        if not match or int(match[1]) < 1:
            self._error("No pages found in PDF.")
            return
        self.count = int(match[1])
        for widget in (self.back, self.page_text, self.forward):
            widget.setVisible(self.count > 1)
        self._show(min(self.number, self.count))

    def _show(self, number):
        self.number = number
        self.back.setEnabled(number > 1)
        self.forward.setEnabled(number < self.count)
        self.page_text.setText(f"{number} / {self.count}")
        self.message.setText("Preparing preview…")
        self.stack.setCurrentWidget(self.message)
        # Bound the longest side independently of TeX's physical page dimensions.
        self._run("pdftocairo", ["-png", "-singlefile", "-f", str(number),
                                "-l", str(number), "-scale-to", "3200", "-", "-"],
                  self._rendered)

    def _rendered(self, image):
        pixmap = QPixmap()
        if not pixmap.loadFromData(image, "PNG"):
            self._error("Could not decode the PDF preview.")
            return
        self.stack.setCurrentWidget(self.canvas)
        self.canvas.display(pixmap)
