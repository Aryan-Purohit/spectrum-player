import math
import numpy as np
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QFontMetrics

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class DualRingVisualizer(BaseVisualizer):
    name = "Dual Ring"

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        top_margin = 52
        avail_h = max(120, h - top_margin)
        cx = w / 2.0
        cy = top_margin + avail_h / 2.0

        # Base geometry scaled to the canvas with a subtle bass pulse
        unit = min(w, avail_h)
        ring_r = unit * 0.24 + frame.bass * 6.0
        ring_w = max(8.0, unit * 0.042)
        inner_r = ring_r - ring_w / 2.0
        outer_start_r = ring_r + ring_w / 2.0 + unit * 0.085

        max_outer_len = unit * 0.18
        max_inner_len = inner_r * 0.48

        # Palette (adapts cleanly to Dark / Light mode)
        if frame.dark_mode:
            ring_col = QColor("#ffffff")
            outer_col = QColor("#ec441e")   # Bright red
            inner_col = QColor("#2eda4a")   # Green
            text_col = QColor("#ffffff")
            sub_col = QColor(255, 255, 255, 210)
        else:
            ring_col = QColor("#1a1a1a")
            outer_col = QColor("#e04f2e")
            inner_col = QColor("#b85d7a")
            text_col = QColor("#1a1a1a")
            sub_col = QColor(26, 26, 26, 200)

        levels = frame.levels
        n_src = len(levels)

        # --- 1. Outer coral rays (spacious, mirrored left/right from 12 o'clock) ---
        n_outer = 24
        outer_vals = np.interp(np.linspace(0, n_src - 1, n_outer), np.arange(n_src), levels)
        outer_pen = QPen(outer_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(outer_pen)

        for i in range(n_outer):
            # Slight power curve so bass spikes pop while highs stay as crisp dots
            val = float(outer_vals[i]) ** 1.35
            length = 1.5 + val * max_outer_len
            offset = ((i + 0.5) / n_outer) * math.pi

            for sign in (1.0, -1.0):
                angle = -math.pi / 2.0 + sign * offset
                cos_a, sin_a = math.cos(angle), math.sin(angle)
                p1 = QPointF(cx + cos_a * outer_start_r, cy + sin_a * outer_start_r)
                p2 = QPointF(cx + cos_a * (outer_start_r + length), cy + sin_a * (outer_start_r + length))
                painter.drawLine(p1, p2)

        # --- 2. Inner pink rays (dense, pointing inward from the ring) ---
        n_inner = 48
        inner_vals = np.interp(np.linspace(0, n_src - 1, n_inner), np.arange(n_src), levels)
        inner_pen = QPen(inner_col, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(inner_pen)

        for i in range(n_inner):
            val = float(inner_vals[i]) ** 1.25
            length = 1.5 + val * max_inner_len
            offset = ((i + 0.5) / n_inner) * math.pi

            for sign in (1.0, -1.0):
                angle = -math.pi / 2.0 + sign * offset
                cos_a, sin_a = math.cos(angle), math.sin(angle)
                r1 = inner_r - 2.0
                r2 = max(10.0, r1 - length)
                painter.drawLine(
                    QPointF(cx + cos_a * r1, cy + sin_a * r1),
                    QPointF(cx + cos_a * r2, cy + sin_a * r2),
                )

        # --- 3. Bold center ring ---
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring_col, ring_w))
        painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # --- 4. Centered Track Title & Artist ---
        title = frame.title or "Spectrum"
        artist = frame.artist or ""

        max_text_w = int(inner_r * 1.55)
        title_size = max(10, int(inner_r * 0.16))
        artist_size = max(9, int(inner_r * 0.13))

        title_font = QFont("Georgia", title_size)
        fm_title = QFontMetrics(title_font)
        elided_title = fm_title.elidedText(title, Qt.TextElideMode.ElideRight, max_text_w)

        painter.setFont(title_font)
        painter.setPen(text_col)
        title_rect = QRectF(cx - max_text_w / 2.0, cy - fm_title.height() - 4, max_text_w, fm_title.height() + 6)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignCenter, elided_title)

        if artist:
            artist_font = QFont("Georgia", artist_size)
            fm_artist = QFontMetrics(artist_font)
            elided_artist = fm_artist.elidedText(artist, Qt.TextElideMode.ElideRight, max_text_w)

            painter.setFont(artist_font)
            painter.setPen(sub_col)
            artist_rect = QRectF(cx - max_text_w / 2.0, cy + 6, max_text_w, fm_artist.height() + 6)
            painter.drawText(artist_rect, Qt.AlignmentFlag.AlignCenter, elided_artist)