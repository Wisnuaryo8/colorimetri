"""Small charts drawn with QPainter (no plotting dependency on the device)."""
from __future__ import annotations

import math

from app.ui import theme
from app.ui.qt import Qt, QtCore, QtGui, QtWidgets
from app.ui.text import fmt

CHANNEL_COLOURS = {"R": "#B3261E", "G": "#2E7D32", "B": "#1F4E99"}


def _nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(1, n - 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=raw)
    start = math.floor(lo / step) * step
    ticks, v = [], start
    while v <= hi + step * 0.5:
        ticks.append(round(v, 10))
        v += step
    return ticks


class XYChart(QtWidgets.QWidget):
    """Scatter points, an optional fitted line, and optional line series."""

    def __init__(self, x_label: str = "", y_label: str = ""):
        super().__init__()
        self.x_label, self.y_label = x_label, y_label
        self.points: list[tuple[float, float, bool]] = []   # x, y, excluded
        self.line: tuple[float, float] | None = None       # slope, intercept
        self.series: list[tuple[list[tuple[float, float]], str]] = []
        self.empty_text = ""
        self.setMinimumHeight(180)

    def set_data(self, points=(), line=None, series=(), empty_text: str = "") -> None:
        self.points = list(points)
        self.line = line
        self.series = list(series)
        self.empty_text = empty_text
        self.update()

    def _ranges(self):
        xs = [p[0] for p in self.points] + [x for s, _ in self.series for x, _ in s]
        ys = [p[1] for p in self.points] + [y for s, _ in self.series for _, y in s]
        if not xs:
            return None
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        if self.line:
            for x in (x0, x1):
                y = self.line[0] * x + self.line[1]
                y0, y1 = min(y0, y), max(y1, y)
        pad = (y1 - y0) * 0.08 or 1.0
        return x0, x1 if x1 > x0 else x0 + 1, y0 - pad, y1 + pad

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(theme.CARD))
        font = p.font()
        font.setPixelSize(15)
        p.setFont(font)
        rng = self._ranges()
        if rng is None:
            p.setPen(QtGui.QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.empty_text)
            return
        x0, x1, y0, y1 = rng
        left, right, top, bottom = 58, 12, 10, 40
        w = self.width() - left - right
        h = self.height() - top - bottom

        def px(x):
            return left + (x - x0) / (x1 - x0) * w

        def py(y):
            return top + (1 - (y - y0) / (y1 - y0)) * h

        grid = QtGui.QPen(QtGui.QColor(theme.LINE))
        p.setPen(grid)
        ink = QtGui.QColor(theme.MUTED)
        for v in _nice_ticks(y0, y1):
            if y0 <= v <= y1:
                y = py(v)
                p.setPen(grid)
                p.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(left + w, y))
                p.setPen(ink)
                p.drawText(QtCore.QRectF(0, y - 10, left - 6, 20),
                           Qt.AlignRight | Qt.AlignVCenter, fmt(v, 0 if abs(y1 - y0) > 20 else 1))
        for v in _nice_ticks(x0, x1):
            if x0 - 1e-9 <= v <= x1 + 1e-9:
                x = px(v)
                p.setPen(ink)
                p.drawText(QtCore.QRectF(x - 30, top + h + 2, 60, 18), Qt.AlignCenter, fmt(v, 1))
        p.setPen(ink)
        p.drawText(QtCore.QRectF(left, top + h + 20, w, 20), Qt.AlignCenter, self.x_label)
        p.save()
        p.translate(14, top + h / 2)
        p.rotate(-90)
        p.drawText(QtCore.QRectF(-h / 2, -10, h, 20), Qt.AlignCenter, self.y_label)
        p.restore()
        p.setPen(QtGui.QPen(QtGui.QColor(theme.FIELD_EDGE), 1))
        p.drawRect(QtCore.QRectF(left, top, w, h))

        if self.line:
            s, b = self.line
            p.setPen(QtGui.QPen(QtGui.QColor(theme.WINE), 2.5))
            p.drawLine(QtCore.QPointF(px(x0), py(s * x0 + b)), QtCore.QPointF(px(x1), py(s * x1 + b)))
        for pts, colour in self.series:
            pen = QtGui.QPen(QtGui.QColor(colour), 2)
            p.setPen(pen)
            for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
                p.drawLine(QtCore.QPointF(px(xa), py(ya)), QtCore.QPointF(px(xb), py(yb)))
            p.setBrush(QtGui.QColor(colour))
            for xa, ya in pts:
                p.drawEllipse(QtCore.QPointF(px(xa), py(ya)), 3, 3)
        for x, y, excluded in self.points:
            c = QtCore.QPointF(px(x), py(y))
            if excluded:
                p.setBrush(Qt.NoBrush)
                p.setPen(QtGui.QPen(QtGui.QColor(theme.MUTED), 2))
                p.drawEllipse(c, 6, 6)
                p.drawLine(c + QtCore.QPointF(-4, -4), c + QtCore.QPointF(4, 4))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QtGui.QColor(theme.INK))
                p.drawEllipse(c, 5.5, 5.5)


class Histogram(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.hist = None
        self.setMinimumHeight(120)

    def set_hist(self, hist) -> None:
        self.hist = hist
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(theme.CARD))
        if self.hist is None:
            return
        w, h = self.width() - 16, self.height() - 26
        peak = max(1, int(self.hist.max()))
        bins = self.hist.shape[1]
        for ch, name in enumerate("RGB"):
            p.setPen(QtGui.QPen(QtGui.QColor(CHANNEL_COLOURS[name]), 2))
            prev = None
            for i, v in enumerate(self.hist[ch]):
                pt = QtCore.QPointF(8 + i / (bins - 1) * w, 6 + h - v / peak * h)
                if prev is not None:
                    p.drawLine(prev, pt)
                prev = pt
        font = p.font()
        font.setPixelSize(15)
        p.setFont(font)
        p.setPen(QtGui.QColor(theme.MUTED))
        p.drawText(QtCore.QRectF(8, h + 8, w, 18), Qt.AlignLeft, "0")
        p.drawText(QtCore.QRectF(8, h + 8, w, 18), Qt.AlignRight, "255")


class RangeBar(QtWidgets.QWidget):
    """Where the reading sits in the calibrated range.

    The bar runs between the colours this device recorded for the lowest and
    the highest standard of the calibration in use.
    """

    def __init__(self):
        super().__init__()
        self.low_rgb = self.high_rgb = None
        self.x_max = 2.0
        self.value = None
        self.lod = self.loq = None
        self.setMinimumHeight(56)
        self.setAccessibleName("calibration range")

    def set_data(self, value, x_max, lod, loq, low_rgb, high_rgb) -> None:
        self.value, self.x_max, self.lod, self.loq = value, x_max, lod, loq
        self.low_rgb, self.high_rgb = low_rgb, high_rgb
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        x0, x1 = 10, self.width() - 10
        top, bar_h = 6, 18
        grad = QtGui.QLinearGradient(x0, 0, x1, 0)
        lo = QtGui.QColor(*[int(v) for v in self.low_rgb]) if self.low_rgb else QtGui.QColor(theme.LINE)
        hi = QtGui.QColor(*[int(v) for v in self.high_rgb]) if self.high_rgb else QtGui.QColor(theme.LINE)
        grad.setColorAt(0, lo)
        grad.setColorAt(1, hi)
        p.setPen(QtGui.QPen(QtGui.QColor(theme.FIELD_EDGE), 1))
        p.setBrush(QtGui.QBrush(grad))
        p.drawRoundedRect(QtCore.QRectF(x0, top, x1 - x0, bar_h), 4, 4)

        def pos(v):
            return x0 + max(0.0, min(1.0, v / self.x_max)) * (x1 - x0)

        font = p.font()
        font.setPixelSize(15)
        p.setFont(font)
        p.setPen(QtGui.QPen(QtGui.QColor(theme.INK), 1))
        for v in (self.lod, self.loq):
            if v is not None:
                x = pos(v)
                p.drawLine(QtCore.QPointF(x, top - 3), QtCore.QPointF(x, top + bar_h + 3))
        if self.value is not None:
            x = pos(self.value)
            tri = QtGui.QPolygonF([QtCore.QPointF(x, top + bar_h + 2),
                                   QtCore.QPointF(x - 8, top + bar_h + 16),
                                   QtCore.QPointF(x + 8, top + bar_h + 16)])
            p.setBrush(QtGui.QColor(theme.INK))
            p.setPen(Qt.NoPen)
            p.drawPolygon(tri)
        p.setPen(QtGui.QColor(theme.MUTED))
        p.drawText(QtCore.QRectF(x0, top + bar_h + 16, 80, 18), Qt.AlignLeft, "0")
        p.drawText(QtCore.QRectF(x1 - 160, top + bar_h + 16, 160, 18), Qt.AlignRight,
                   f"{fmt(self.x_max, 1)} mM")
