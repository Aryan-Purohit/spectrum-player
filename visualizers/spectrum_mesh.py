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
        self._fractal_amp = 0.0
        self._bass_pulse = 0.0

        # Build a 3D Quad-Sphere (6 cube faces projected onto unit sphere)
        # Gives clean orthogonal dotted mesh lines with zero pole pinching.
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

        # Normalize onto the unit sphere
        inv_len = 1.0 / np.sqrt(xs * xs + ys * ys + zs * zs)
        self._x0 = xs * inv_len
        self._y0 = ys * inv_len
        self._z0 = zs * inv_len

    def reset(self) -> None:
        self._phase = 0.0
        self._rot_y = 0.0
        self._rot_x = 0.35
        self._fractal_amp = 0.0
        self._bass_pulse = 0.0

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        top_margin = 52
        avail_h = max(120, h - top_margin)
        cx = w / 2.0
        cy = top_margin + avail_h / 2.0

        # Smooth audio envelopes
        target_amp = min(1.3, (frame.bass * 0.9 + frame.mid * 0.75 + frame.treble * 0.25) * 1.4)
        if target_amp > self._fractal_amp:
            self._fractal_amp = self._fractal_amp * 0.42 + target_amp * 0.58
        else:
            self._fractal_amp = self._fractal_amp * 0.86 + target_amp * 0.14

        if frame.bass > self._bass_pulse:
            self._bass_pulse = self._bass_pulse * 0.38 + frame.bass * 0.62
        else:
            self._bass_pulse = self._bass_pulse * 0.85 + frame.bass * 0.15

        # Continuous 3D tumble + wave evolution (accelerates subtly with the beat)
        self._phase += 0.018 + self._fractal_amp * 0.025
        self._rot_y += 0.008 + self._bass_pulse * 0.012
        self._rot_x = 0.35 + 0.28 * math.sin(self._phase * 0.35)

        radius = min(w, avail_h) * 0.38 * (1.0 + self._bass_pulse * 0.065)

        if frame.dark_mode:
            r, g, b = 255, 235, 25
        else:
            r, g, b = 210, 140, 0

        levels = frame.levels
        n_lvl = len(levels)

        # --- 1. 3D Audio-Reactive Fractal Displacement on the Sphere ---
        x0, y0, z0 = self._x0, self._y0, self._z0
        t = self._phase

        # 3D wave field: pinches and billows the sphere surface into flowing ridges
        w1 = np.sin(x0 * 2.6 + t * 0.9) * np.cos(y0 * 2.4 - t * 0.7) * np.sin(z0 * 2.2 + t * 0.6)
        w2 = np.cos((x0 - y0) * 3.2 + t * 1.1) * np.sin((y0 + z0) * 2.8 - t * 0.8)

        # Radial displacement (inward/outward folds) + tangential swirl
        disp = 1.0 - (0.36 * self._fractal_amp) * (0.65 * w1 + 0.35 * w2 + 0.25)
        swirl = 0.28 * self._fractal_amp * np.sin(y0 * 2.5 + t)
        cs, sn = np.cos(swirl), np.sin(swirl)

        xs = (x0 * cs - z0 * sn) * disp
        ys = y0 * disp
        zs = (x0 * sn + z0 * cs) * disp

        # --- 2. 3D Rotation (Y then X) + Perspective Projection ---
        cy_r, sy_r = math.cos(self._rot_y), math.sin(self._rot_y)
        cx_r, sx_r = math.cos(self._rot_x), math.sin(self._rot_x)

        x1 = xs * cy_r + zs * sy_r
        z1 = -xs * sy_r + zs * cy_r
        y2 = ys * cx_r - z1 * sx_r
        z2 = ys * sx_r + z1 * cx_r

        # Perspective projection (camera at z = 2.8)
        cam_d = 2.8
        persp = cam_d / (cam_d - z2 * 0.85)
        # Normalize so resting sphere hugs the outer ring cleanly
        scale_norm = radius * 0.94
        px_n = x1 * persp
        py_n = y2 * persp

        # Softly keep displaced peaks inside the outer ring
        mag = np.hypot(px_n, py_n)
        clamp = np.where(mag > 1.03, 1.03 / (mag + 1e-6), 1.0)
        px = cx + px_n * clamp * scale_norm
        py = cy + py_n * clamp * scale_norm

        # --- 3. Depth-Sorted Additive Rendering (Back -> Front) ---
        painter.save()
        if frame.dark_mode:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            buckets = [
                (z2 < -0.45, 42, 1.3),
                ((z2 >= -0.45) & (z2 < 0.0), 80, 1.7),
                ((z2 >= 0.0) & (z2 < 0.45), 135, 2.1),
                (z2 >= 0.45, 200, 2.5),
            ]
        else:
            buckets = [
                (z2 < -0.45, 65, 1.3),
                ((z2 >= -0.45) & (z2 < 0.0), 115, 1.7),
                ((z2 >= 0.0) & (z2 < 0.45), 175, 2.1),
                (z2 >= 0.45, 235, 2.5),
            ]

        for mask, alpha, dot_size in buckets:
            if not np.any(mask):
                continue
            pts = QPolygonF([QPointF(float(xi), float(yi)) for xi, yi in zip(px[mask], py[mask])])
            painter.setPen(QPen(QColor(r, g, b, alpha), dot_size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawPoints(pts)

        # --- 4. Smooth Glowing Outer Ring with Inward Audio Lobes ---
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
            lobe = (float(smooth_ring[i]) ** 1.35) * (radius * 0.11)
            ri = radius - 2.5 - lobe
            pt = QPointF(cx + math.cos(ang) * ri, cy + math.sin(ang) * ri)
            if i == 0:
                inner_path.moveTo(pt)
            else:
                inner_path.lineTo(pt)
        inner_path.closeSubpath()

        band_path = outer_path.subtracted(inner_path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(r, g, b, 175 if frame.dark_mode else 210)))
        painter.drawPath(band_path)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for stroke_w, alpha in ((16.0, 22), (8.0, 55), (2.5, 195)):
            painter.setPen(QPen(QColor(r, g, b, alpha), stroke_w))
            painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.restore()