import math
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QLinearGradient, QPen, QBrush

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class SpectrumBarsVisualizer(BaseVisualizer):
    name = "Spectrum Bars"

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        num_bars = len(frame.levels)
        margin_x, top_margin, bottom_margin = 24, 62, 24
        usable_w = w - 2 * margin_x
        usable_h = max(40, h - top_margin - bottom_margin)
        gap = 4
        bar_w = max(2.0, (usable_w - gap * (num_bars - 1)) / num_bars)

        grad = QLinearGradient(0, h - bottom_margin, 0, top_margin)
        if frame.dark_mode:
            grad.setColorAt(0.0, QColor(0, 120, 212, 215))
            grad.setColorAt(0.55, QColor(96, 205, 255, 235))
            grad.setColorAt(1.0, QColor(180, 234, 255, 250))
            peak_color = QColor(255, 255, 255, 215)
        else:
            grad.setColorAt(0.0, QColor(0, 90, 158, 225))
            grad.setColorAt(0.55, QColor(0, 120, 212, 235))
            grad.setColorAt(1.0, QColor(56, 178, 255, 245))
            peak_color = QColor(0, 75, 140, 210)

        painter.setPen(Qt.PenStyle.NoPen)

        for i in range(num_bars):
            x = margin_x + i * (bar_w + gap)
            bar_h = max(3.0, float(frame.levels[i]) * usable_h)
            y = h - bottom_margin - bar_h

            painter.setBrush(QBrush(grad))
            painter.drawRoundedRect(QRectF(x, y, bar_w, bar_h), 2.5, 2.5)

            peak_y = h - bottom_margin - (float(frame.peaks[i]) * usable_h) - 4
            painter.setBrush(QBrush(peak_color))
            painter.drawRoundedRect(QRectF(x, min(peak_y, h - bottom_margin - 3), bar_w, 2.5), 1.2, 1.2)


@register_visualizer
class WaveformVisualizer(BaseVisualizer):
    name = "Waveform"

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        mid_y = (h + 32) / 2.0
        n = len(frame.waveform)
        step = w / max(1, n - 1)

        line_col = QColor(255, 255, 255, 22) if frame.dark_mode else QColor(0, 0, 0, 22)
        painter.setPen(QPen(line_col, 1))
        painter.drawLine(0, int(mid_y), w, int(mid_y))

        grad = QLinearGradient(0, 0, w, 0)
        if frame.dark_mode:
            grad.setColorAt(0.0, QColor("#0078d4"))
            grad.setColorAt(0.5, QColor("#60cdff"))
            grad.setColorAt(1.0, QColor("#99ebff"))
        else:
            grad.setColorAt(0.0, QColor("#004578"))
            grad.setColorAt(0.5, QColor("#0067c0"))
            grad.setColorAt(1.0, QColor("#0099bc"))

        for width, alpha in [(5.5, 50), (2.0, 245)]:
            pen = QPen(QBrush(grad), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setOpacity(alpha / 255.0)
            prev = QPointF(0, mid_y)
            for i, sample in enumerate(frame.waveform):
                pt = QPointF(i * step, mid_y - float(sample) * ((h - 60) * 0.42))
                if i > 0:
                    painter.drawLine(prev, pt)
                prev = pt
        painter.setOpacity(1.0)


@register_visualizer
class RadialPulseVisualizer(BaseVisualizer):
    name = "Radial Pulse"

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        cx, cy = w / 2.0, (h + 36) / 2.0
        n_side = len(frame.levels) // 2  # 28 bars per side = 56 total
        base_r = min(w, h - 50) * 0.18 + frame.bass * 18.0
        max_len = min(w, h - 50) * 0.25

        ring_col = QColor(96, 205, 255, 175) if frame.dark_mode else QColor(0, 103, 192, 175)
        fill_col = QColor(96, 205, 255, 22) if frame.dark_mode else QColor(0, 103, 192, 18)
        painter.setPen(QPen(ring_col, 1.5))
        painter.setBrush(QBrush(fill_col))
        painter.drawEllipse(QPointF(cx, cy), base_r, base_r)

        for i in range(n_side):
            lvl = 0.5 * (float(frame.levels[2 * i]) + float(frame.levels[2 * i + 1]))
            length = 5.0 + lvl * max_len
            offset = ((i + 0.5) / n_side) * math.pi

            t = i / max(1, n_side - 1)
            if frame.dark_mode:
                color = QColor(int(40 + 90 * t), int(165 + 65 * t), 255, 225)
            else:
                color = QColor(0, int(90 + 70 * t), int(175 + 60 * t), 225)
            pen = QPen(color, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)

            for sign in (1.0, -1.0):
                angle = -math.pi / 2.0 + sign * offset
                cos_a, sin_a = math.cos(angle), math.sin(angle)
                x1 = cx + cos_a * (base_r + 6)
                y1 = cy + sin_a * (base_r + 6)
                x2 = cx + cos_a * (base_r + 6 + length)
                y2 = cy + sin_a * (base_r + 6 + length)
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))