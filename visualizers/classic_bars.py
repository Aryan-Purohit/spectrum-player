import numpy as np
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QColor, QBrush

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class ClassicBarsVisualizer(BaseVisualizer):
    name = "Classic Bars"

    def __init__(self) -> None:
        self._n_cols = 28
        self._n_segs = 22

    @staticmethod
    def _segment_color(seg_idx: int, n_segs: int, dark_mode: bool, lit: bool) -> QColor:
        ratio = (seg_idx + 1) / n_segs

        if ratio <= 0.62:
            # Classic VU green
            r, g, b = (30, 230, 90) if dark_mode else (18, 175, 65)
        elif ratio <= 0.84:
            # Warm amber / yellow
            r, g, b = (255, 210, 30) if dark_mode else (225, 165, 0)
        else:
            # Peak / clip red
            r, g, b = (255, 50, 50) if dark_mode else (220, 35, 35)

        if lit:
            return QColor(r, g, b, 245)
        # Subtle unlit LED matrix cell
        return QColor(r, g, b, 24 if dark_mode else 28)

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        pad_x = 24.0
        top_margin = 56.0
        pad_bottom = 18.0

        usable_w = max(80.0, w - 2.0 * pad_x)
        usable_h = max(80.0, h - top_margin - pad_bottom)

        # Resample 56 FFT bars into 28 wider hardware columns
        src_x = np.arange(len(frame.levels))
        dst_x = np.linspace(0, len(frame.levels) - 1, self._n_cols)
        levels = np.interp(dst_x, src_x, frame.levels)
        peaks = np.interp(dst_x, src_x, frame.peaks)

        col_gap = max(3.0, usable_w * 0.006)
        seg_gap = max(2.0, usable_h * 0.01)

        col_w = (usable_w - col_gap * (self._n_cols - 1)) / self._n_cols
        seg_h = (usable_h - seg_gap * (self._n_segs - 1)) / self._n_segs
        radius = min(2.0, seg_h * 0.3)

        painter.setPen(Qt.PenStyle.NoPen)

        for c in range(self._n_cols):
            x = pad_x + c * (col_w + col_gap)
            lit_count = int(round(float(levels[c]) * self._n_segs))
            peak_idx = int(round(float(peaks[c]) * self._n_segs)) - 1

            for s in range(self._n_segs):
                # Draw from bottom (s = 0) to top (s = n_segs - 1)
                y = (h - pad_bottom) - (s + 1) * seg_h - s * seg_gap
                is_lit = (s < lit_count) or (s == peak_idx and peak_idx >= 0)

                col = self._segment_color(s, self._n_segs, frame.dark_mode, is_lit)
                rect = QRectF(x, y, col_w, seg_h)

                # Soft LED bleed on lit cells in dark mode
                if is_lit and frame.dark_mode:
                    glow = QColor(col.red(), col.green(), col.blue(), 42)
                    painter.setBrush(QBrush(glow))
                    painter.drawRoundedRect(rect.adjusted(-1.5, -1.5, 1.5, 1.5), radius + 1.0, radius + 1.0)

                painter.setBrush(QBrush(col))
                painter.drawRoundedRect(rect, radius, radius)