import math
import numpy as np
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QPen, QBrush, QPolygonF

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class SpectrumMeshVisualizer(BaseVisualizer):
    name = "Spectrum Mesh"

    def __init__(self) -> None:
        self._phase = 0.0
        self._rot_y = 0.0
        self._rot_x = 0.35
        self._bass_env = 0.0
        self._energy_env = 0.0

        # 3D Quad-Sphere (6 cube faces normalized onto a unit sphere)
        # Clean orthogonal dotted mesh lines with zero pole pinching.
        n = 26  # 6 * 26 * 26 = 4,056 particles
        lin = np.linspace(-1.0, 1.0, n, dtype=np.float32)
        u, v = np.meshgrid(lin, lin)
        u = u.ravel()
        v = v.ravel()
        ones = np.ones_like(u)

        faces = [
            (u, v, ones),    # +Z
            (u, v, -ones),   # -Z
            (ones, u, v),    # +X
            (-ones, u, v),   # -X
            (u, ones, v),    # +Y
            (u, -ones, v),   # -Y
        ]

        xs = np.concatenate([f[0] for f in faces])
        ys = np.concatenate([f[1] for f in faces])
        zs = np.concatenate([f[2] for f in faces])

        inv_len = 1.0 / np.sqrt(xs * xs + ys * ys + zs * zs)
        self._x0 = xs * inv_len
        self._y0 = ys * inv_len
        self._z0 = zs * inv_len

    def reset(self) -> None:
        self._phase = 0.0
        self._rot_y = 0.0
        self._rot_x = 0.35
        self._bass_env = 0.0
        self._energy_env = 0.0

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        top_margin = 52
        avail_h = max(120, h - top_margin)
        cx = w / 2.0
        cy = top_margin + avail_h / 2.0

        # Fast attack on kicks, smooth liquid release
        if frame.bass > self._bass_env:
            self._bass_env = self._bass_env * 0.32 + frame.bass * 0.68
        else:
            self._bass_env = self._bass_env * 0.84 + frame.bass * 0.16

        energy = min(1.35, (frame.bass * 0.75 + frame.mid * 0.85 + frame.treble * 0.35) * 1.45)
        if energy > self._energy_env:
            self._energy_env = self._energy_env * 0.38 + energy * 0.62
        else:
            self._energy_env = self._energy_env * 0.88 + energy * 0.12

        # Continuous 3D tumble + wave evolution
        self._phase += 0.020 + self._energy_env * 0.026
        self._rot_y += 0.009 + self._bass_env * 0.014
        self._rot_x = 0.35 + 0.28 * math.sin(self._phase * 0.35)

        # Whole orb expands outward on bass hits
        radius = min(w, avail_h) * 0.34 * (1.0 + self._bass_env * 0.16)

        if frame.dark_mode:
            r, g, b = 255, 235, 25
        else:
            r, g, b = 210, 140, 0

        levels = frame.levels
        n_lvl = len(levels)

        # --- 1. 3D Traveling Wave Peel (dots appear/disappear across the sphere) ---
        x0, y0, z0 = self._x0, self._y0, self._z0
        t = self._phase

        wave = (
            0.55 * np.sin(x0 * 2.4 + y0 * 1.6 + t * 0.95)
            + 0.45 * np.cos(y0 * 2.2 - z0 * 2.0 - t * 0.75)
        )
        wave_01 = 0.5 + 0.5 * wave

        # Higher audio energy lowers the threshold so more of the 3D sphere appears
        threshold = 0.76 - 0.62 * min(1.0, self._energy_env)
        peel = np.clip((wave_01 - threshold) / max(0.15, 1.0 - threshold), 0.0, 1.0)
        peel = peel * peel * (3.0 - 2.0 * peel)
        visible = peel > 0.02

        painter.save()
        if frame.dark_mode:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)

        if np.any(visible):
            xv, yv, zv = x0[visible], y0[visible], z0[visible]
            pv = peel[visible]

            # 3D surface ripple + subtle tangential swirl
            ripple = np.sin(xv * 2.8 + t) * np.cos(yv * 2.5 - t * 0.8) * np.sin(zv * 2.3 + t * 0.6)
            disp = 1.0 - (0.28 * self._energy_env) * (0.6 * ripple + 0.25) * pv
            swirl = 0.24 * self._energy_env * np.sin(yv * 2.4 + t) * pv
            cs, sn = np.cos(swirl), np.sin(swirl)

            xs = (xv * cs - zv * sn) * disp
            ys = yv * disp
            zs = (xv * sn + zv * cs) * disp

            # 3D Rotation (Y then X) + Perspective Projection
            cy_r, sy_r = math.cos(self._rot_y), math.sin(self._rot_y)
            cx_r, sx_r = math.cos(self._rot_x), math.sin(self._rot_x)

            x1 = xs * cy_r + zs * sy_r
            z1 = -xs * sy_r + zs * cy_r
            y2 = ys * cx_r - z1 * sx_r
            z2 = ys * sx_r + z1 * cx_r

            cam_d = 2.8
            persp = cam_d / (cam_d - z2 * 0.85)
            px_n = x1 * persp
            py_n = y2 * persp

            # Keep dots cleanly inside the glowing outer ring
            mag = np.hypot(px_n, py_n)
            clamp = np.where(mag > 0.99, 0.99 / (mag + 1e-6), 1.0)
            px = cx + px_n * clamp * (radius * 0.95)
            py = cy + py_n * clamp * (radius * 0.95)

            # Depth-sorted additive rendering (back hemisphere dim -> front bright)
            if frame.dark_mode:
                buckets = [
                    (z2 < -0.45, 42, 1.3),
                    ((z2 >= -0.45) & (z2 < 0.0), 85, 1.7),
                    ((z2 >= 0.0) & (z2 < 0.45), 145, 2.1),
                    (z2 >= 0.45, 215, 2.5),
                ]
            else:
                buckets = [
                    (z2 < -0.45, 65, 1.3),
                    ((z2 >= -0.45) & (z2 < 0.0), 115, 1.7),
                    ((z2 >= 0.0) & (z2 < 0.45), 175, 2.1),
                    (z2 >= 0.45, 235, 2.5),
                ]

            for b_mask, alpha, dot_size in buckets:
                if not np.any(b_mask):
                    continue
                pts = QPolygonF([QPointF(float(xi), float(yi)) for xi, yi in zip(px[b_mask], py[b_mask])])
                painter.setPen(QPen(QColor(r, g, b, alpha), dot_size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawPoints(pts)

        # --- 2. Smooth Glowing Audio-Reactive Outer Ring ---
        n_ring = 180
        angles = np.linspace(-math.pi, math.pi, n_ring, endpoint=False)
        half = n_ring // 2
        half_vals = np.interp(np.linspace(0, n_lvl - 1, half), np.arange(n_lvl), levels)
        ring_vals = np.concatenate([half_vals[::-1], half_vals])

        kernel = np.array([1, 2, 3, 4, 5, 4, 3, 2, 1], dtype=np.float32)
        kernel /= kernel.sum()
        padded = np.concatenate([ring_vals[-4:], ring_vals, ring_vals[:4]])
        smooth_ring = np.convolve(padded, kernel, mode="valid")

        outer_path = QPainterPath()
        outer_path.addEllipse(QPointF(cx, cy), radius, radius)

        inner_path = QPainterPath()
        for i, ang in enumerate(angles):
            lobe = (float(smooth_ring[i]) ** 1.3) * (radius * 0.12)
            ri = radius - 3.5 - lobe
            pt = QPointF(cx + math.cos(ang) * ri, cy + math.sin(ang) * ri)
            if i == 0:
                inner_path.moveTo(pt)
            else:
                inner_path.lineTo(pt)
        inner_path.closeSubpath()

        band_path = outer_path.subtracted(inner_path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(r, g, b, 215 if frame.dark_mode else 230)))
        painter.drawPath(band_path)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for stroke_w, alpha in ((18.0, 24), (9.0, 65), (3.0, 210)):
            painter.setPen(QPen(QColor(r, g, b, alpha), stroke_w))
            painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.restore()