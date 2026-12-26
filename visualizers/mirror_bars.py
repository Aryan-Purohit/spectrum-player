from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QColor, QLinearGradient, QBrush

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class MirrorBarsVisualizer(BaseVisualizer):
    name = "Mirror Bars"

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        n = len(frame.levels)
        margin_x = 24
        top_margin = 62
        bottom_margin = 24
        usable_w = w - 2 * margin_x
        usable_h = max(40, h - top_margin - bottom_margin)
        mid_y = top_margin + usable_h / 2.0
        gap = 4
        bar_w = max(2.0, (usable_w - gap * (n - 1)) / n)

        # Symmetrical Fluent gradient radiating from the center line
        grad = QLinearGradient(0, top_margin, 0, h - bottom_margin)
        if frame.dark_mode:
            grad.setColorAt(0.0, QColor(180, 234, 255, 250))
            grad.setColorAt(0.5, QColor(0, 120, 212, 225))
            grad.setColorAt(1.0, QColor(180, 234, 255, 250))
        else:
            grad.setColorAt(0.0, QColor(56, 178, 255, 245))
            grad.setColorAt(0.5, QColor(0, 90, 158, 230))
            grad.setColorAt(1.0, QColor(56, 178, 255, 245))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))

        for i, lvl in enumerate(frame.levels):
            half_h = max(2.0, float(lvl) * (usable_h * 0.48))
            x = margin_x + i * (bar_w + gap)
            painter.drawRoundedRect(QRectF(x, mid_y - half_h, bar_w, half_h * 2), 2.5, 2.5)