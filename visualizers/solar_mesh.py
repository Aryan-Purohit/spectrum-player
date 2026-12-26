import math
import numpy as np
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QPen, QBrush, QPolygonF

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class SolarMeshVisualizer(BaseVisualizer):
    name = "Solar Mesh"

    def __init__(self) -> None:
        self._phase = 0.0
        # Precompute a 3D parametric ribbon/sphere grid (36 rings x 48 points = 1,728 dots)
        u = np.linspace(0.0, 2.0 * math.pi, 48, endpoint=False)
        v = np.linspace(-math.pi / 2.0, math.pi / 2.0, 36)
        self._u, self._v = np.meshgrid(u, v)
        self._u = self._u.ravel()
        self._v = self._v.ravel()
        # Precompute normalized frequency index for each latitude band
        self._band_pos = (self._v + math.pi / 2.0) / math.pi

    def reset(self) -> None:
        self._phase = 0.0

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        top_margin = 52
        avail_h = max(120, h - top_margin)
        cx = w / 2.0
        cy = top_margin + avail_h / 2.0
        radius = min(w, avail_h) * 0.38

        # Advance 3D rotation (speeds up slightly on bass hits)
        self._phase += 0.018 + frame.bass * 0.035

        # Palette: electric neon yellow in dark mode, rich amber-gold in light mode
        if frame.dark_mode:
            r, g, b = 255, 238, 20
        else:
            r, g, b = 210, 145, 0

        levels = frame.levels
        n_lvl = len(levels)

        # --- 1. 3D Twisted Particle Mesh (vectorized NumPy) ---
        # Map each dot's latitude to the audio spectrum for organic surface ripples
        idx = np.clip((self._band_pos * (n_lvl - 1)).astype(np.int32), 0, n_lvl - 1)
        amp = levels[idx]

        # Pinch & twist the sphere into a flowing 3D wave ribbon
        twist = 1.6 * np.sin(self._v * 2.0 + self._phase) + frame.mid * 1.4
        u_t = self._u + twist
        ripple = 1.0 - 0.32 * np.abs(np.sin(self._u * 1.5 - self._phase * 1.2))
        rad_mod = (0.72 + 0.28 * amp) * ripple

        cos_v = np.cos(self._v)
        x = rad_mod * cos_v * np.cos(u_t)
        y = rad_mod * np.sin(self._v) + 0.22 * np.sin(self._u * 2.0 + self._phase) * (0.4 + frame.bass)
        z = rad_mod * cos_v * np.sin(u_t)

        # Rotate in 3D around Y and X axes
        ry = self._phase * 0.7
        rx = 0.45 + 0.25 * math.sin(self._phase * 0.5)
        cy_r, sy_r = math.cos(ry), math.sin(ry)
        cx_r, sx_r = math.cos(rx), math.sin(rx)

        x1 = x * cy_r + z * sy_r
        z1 = -x * sy_r + z * cy_r
        y2 = y * cx_r - z1 * sx_r
        z2 = y * sx_r + z1 * cx_r

        # Perspective projection
        persp = 2.6 / (2.6 - z2 * 0.65)
        px = cx + x1 * radius * 0.92 * persp
        py = cy + y2 * radius * 0.92 * persp

        # Keep dots neatly inside the outer orb boundary
        dist = np.hypot(px - cx, py - cy)
        inside = dist <= (radius * 0.97)

        # Draw in 3 depth buckets (back/dim -> mid -> front/bright) for 3D depth
        buckets = [
            (z2 < -0.25, 75, 1.8),
            ((z2 >= -0.25) & (z2 < 0.30), 155, 2.3),
            (z2 >= 0.30, 240, 2.9),
        ]
        for mask, alpha, dot_size in buckets:
            m = mask & inside
            if not np.any(m):
                continue
            pts = QPolygonF([QPointF(float(xi), float(yi)) for xi, yi in zip(px[m], py[m])])
            pen = QPen(QColor(r, g, b, alpha), dot_size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawPoints(pts)

        # --- 2. Glowing Outer Ring with Inward Audio Lobes ---
        n_ring = 96
        angles = np.linspace(0.0, 2.0 * math.pi, n_ring, endpoint=False)
        # Mirror spectrum symmetrically around the perimeter
        half = n_ring // 2
        half_vals = np.interp(np.linspace(0, n_lvl - 1, half), np.arange(n_lvl), levels)
        ring_vals = np.concatenate([half_vals, half_vals[::-1]])

        # Outer perfect circle path
        outer_path = QPainterPath()
        outer_path.addEllipse(QPointF(cx, cy), radius, radius)

        # Inner undulating wave boundary (creates the thick glowing crescent lobes)
        inner_path = QPainterPath()
        for i, ang in enumerate(angles):
            lobe = (float(ring_vals[i]) ** 1.3) * (radius * 0.14)
            ri = radius - 3.0 - lobe
            pt = QPointF(cx + math.cos(ang) * ri, cy + math.sin(ang) * ri)
            if i == 0:
                inner_path.moveTo(pt)
            else:
                inner_path.lineTo(pt)
        inner_path.closeSubpath()

        # Fill the band between the outer circle and the inner wave
        band_path = outer_path.subtracted(inner_path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(r, g, b, 225)))
        painter.drawPath(band_path)

        # Soft layered neon halo around the outer ring
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for stroke_w, alpha in ((14.0, 28), (7.0, 75), (2.5, 245)):
            painter.setPen(QPen(QColor(r, g, b, alpha), stroke_w))
            painter.drawEllipse(QPointF(cx, cy), radius, radius)