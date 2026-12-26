import math
import numpy as np
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QPolygonF

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class WarpTunnelVisualizer(BaseVisualizer):
    name = "Warp Tunnel"

    def __init__(self) -> None:
        self._n_rings = 24
        self._n_pts = 48
        self._phase = 0.0
        self._bass_env = 0.0
        self._mid_env = 0.0

        # Precompute unit angles around each ring
        self._angles = np.linspace(0.0, 2.0 * math.pi, self._n_pts, endpoint=False, dtype=np.float32)
        self._cos_a = np.cos(self._angles)
        self._sin_a = np.sin(self._angles)

        # Each ring holds: depth z in (0.04..1.0], rotation offset, and a spectrum snapshot
        self._z = np.linspace(0.06, 1.0, self._n_rings, dtype=np.float32)
        self._rot = np.linspace(0.0, 1.2, self._n_rings, dtype=np.float32)
        self._snapshots = np.zeros((self._n_rings, self._n_pts), dtype=np.float32)
        self._spawn_idx = 0

    def reset(self) -> None:
        self._phase = 0.0
        self._bass_env = 0.0
        self._mid_env = 0.0
        self._z = np.linspace(0.06, 1.0, self._n_rings, dtype=np.float32)
        self._snapshots.fill(0.0)
        self._spawn_idx = 0

    def _sample_mirrored_spectrum(self, levels: np.ndarray) -> np.ndarray:
        """Resamples levels into a smooth, symmetrically mirrored ring profile."""
        half = self._n_pts // 2
        half_vals = np.interp(np.linspace(0, len(levels) - 1, half), np.arange(len(levels)), levels)
        ring = np.concatenate([half_vals, half_vals[::-1]]).astype(np.float32)
        # Light circular smoothing so ring contours stay fluid
        kernel = np.array([0.15, 0.2, 0.3, 0.2, 0.15], dtype=np.float32)
        padded = np.concatenate([ring[-2:], ring, ring[:2]])
        return np.convolve(padded, kernel, mode="valid")

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        top_margin = 52
        avail_h = max(120, h - top_margin)
        cx = w / 2.0
        cy = top_margin + avail_h / 2.0
        base_scale = min(w, avail_h) * 0.44

        # Smooth elastic audio envelopes
        if frame.bass > self._bass_env:
            self._bass_env = self._bass_env * 0.35 + frame.bass * 0.65
        else:
            self._bass_env = self._bass_env * 0.86 + frame.bass * 0.14

        self._mid_env = self._mid_env * 0.85 + frame.mid * 0.15

        # Advance tunnel motion (bass boosts forward warp speed)
        speed = 0.0065 + self._bass_env * 0.022
        self._phase += 0.015 + self._mid_env * 0.02
        self._z -= speed

        # Respawn rings that pass the camera at the far end with a fresh spectrum snapshot
        live_profile = self._sample_mirrored_spectrum(frame.levels)
        for i in range(self._n_rings):
            if self._z[i] <= 0.04:
                self._z[i] += 0.96
                self._snapshots[i] = live_profile
                self._spawn_idx += 1
                self._rot[i] = self._spawn_idx * 0.08

        # Sort back-to-front (largest z first)
        order = np.argsort(self._z)[::-1]

        painter.save()
        if frame.dark_mode:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)

        sway = min(w, avail_h) * (0.12 + self._mid_env * 0.14)
        ring_polys: list[tuple[float, QPolygonF, QColor]] = []

        for idx in order:
            z = float(self._z[idx])
            # Perspective projection
            persp = 0.24 / (z + 0.08)

            # Curved wormhole vanishing point (0 offset near camera, bends in distance)
            bend = z * z
            ox = cx + math.sin(self._phase * 0.7 + z * 3.2) * sway * bend
            oy = cy + math.cos(self._phase * 0.55 + z * 2.6) * sway * bend

            # Combine stored audio snapshot with a subtle live bass pulse
            rot = float(self._rot[idx]) + self._phase * 0.25
            cr, sr = math.cos(rot), math.sin(rot)
            ca = self._cos_a * cr - self._sin_a * sr
            sa = self._sin_a * cr + self._cos_a * sr

            deform = 1.0 + self._snapshots[idx] * 0.42 + self._bass_env * 0.08
            r_px = base_scale * persp * deform

            px = ox + ca * r_px
            py = oy + sa * r_px

            # Smooth fade-in at far end and fade-out right before camera
            far_fade = min(1.0, (1.0 - z) * 4.5)
            near_fade = min(1.0, (z - 0.04) * 10.0)
            alpha_f = max(0.0, min(1.0, far_fade * near_fade))

            # Depth-mapped neon gradient: deep violet/blue far away -> electric cyan near camera
            t_col = max(0.0, min(1.0, 1.0 - z))
            if frame.dark_mode:
                cr_c = int(140 * (1.0 - t_col) + 40 * t_col)
                cg_c = int(70 * (1.0 - t_col) + 220 * t_col)
                cb_c = 255
                alpha = int(alpha_f * (185 + 55 * self._bass_env))
            else:
                cr_c = int(100 * (1.0 - t_col) + 0 * t_col)
                cg_c = int(50 * (1.0 - t_col) + 120 * t_col)
                cb_c = 215
                alpha = int(alpha_f * 200)

            pts = [QPointF(float(x), float(y)) for x, y in zip(px, py)]
            pts.append(pts[0])  # Close the loop
            ring_polys.append((z, QPolygonF(pts), QColor(cr_c, cg_c, cb_c, min(255, alpha))))

        # --- 1. Longitudinal warp rails connecting consecutive rings ---
        rail_step = self._n_pts // 8  # 8 symmetrical rails
        for i in range(len(ring_polys) - 1):
            z1, poly1, col1 = ring_polys[i]
            _, poly2, _ = ring_polys[i + 1]
            rail_col = QColor(col1.red(), col1.green(), col1.blue(), int(col1.alpha() * 0.35))
            painter.setPen(QPen(rail_col, max(0.8, 1.6 * (1.0 - z1))))
            for k in range(0, self._n_pts, rail_step):
                painter.drawLine(poly1[k], poly2[k])

        # --- 2. Concentric audio-deformed rings with soft glow ---
        for z, poly, col in ring_polys:
            stroke_w = max(1.0, 3.0 * (1.0 - z * 0.7))
            if frame.dark_mode:
                glow = QColor(col.red(), col.green(), col.blue(), int(col.alpha() * 0.28))
                painter.setPen(QPen(glow, stroke_w * 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.drawPolyline(poly)

            painter.setPen(QPen(col, stroke_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPolyline(poly)

        painter.restore()