import math
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QLinearGradient, QPen, QBrush

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class SpectrumWaveVisualizer(BaseVisualizer):
    name = "Spectrum Wave"

    def __init__(self) -> None:
        self._n_pts = 160
        self._phase = 0.0
        self._band_envs = np.zeros(4, dtype=np.float32)
        self._band_avg = np.zeros(4, dtype=np.float32)
        self._punch = np.zeros(4, dtype=np.float32)

        # Normalized horizontal coordinates [0..1]
        self._t = np.linspace(0.0, 1.0, self._n_pts, dtype=np.float32)
        # Smooth bell envelope: pinches both ends cleanly to the flat centerline
        self._env = (np.sin(self._t * math.pi) ** 1.85).astype(np.float32)

    def reset(self) -> None:
        self._phase = 0.0
        self._band_envs.fill(0.0)
        self._band_avg.fill(0.0)
        self._punch.fill(0.0)

    def _update_bands(self, frame: AudioFrame) -> None:
        levels = frame.levels
        n = len(levels)
        if n >= 8:
            slices = [
                levels[: max(2, n // 6)],                 # Bass
                levels[n // 6 : n // 2],                  # Low-Mid
                levels[n // 2 : (3 * n) // 4],            # High-Mid
                levels[(3 * n) // 4 :],                   # Treble
            ]
            # Blend peak + mean so sharp kicks and snares aren't averaged away
            raw = np.array(
                [0.45 * float(np.mean(s)) + 0.55 * float(np.max(s)) for s in slices],
                dtype=np.float32,
            )
        else:
            raw = np.array([frame.bass, frame.mid, frame.mid, frame.treble], dtype=np.float32)

        # Snappy attack, crisp elastic release
        rise = raw > self._band_envs
        self._band_envs = np.where(
            rise,
            self._band_envs * 0.15 + raw * 0.85,
            self._band_envs * 0.78 + raw * 0.22,
        )

        # Transient punch: detect sudden jumps above each band's rolling baseline
        self._band_avg = self._band_avg * 0.92 + raw * 0.08
        delta = np.maximum(0.0, raw - self._band_avg * 1.15)
        self._punch = np.maximum(self._punch * 0.72, delta * 1.8)

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        self._update_bands(frame)

        top_margin = 52.0
        avail_h = max(120.0, h - top_margin)
        cy = top_margin + avail_h * 0.5
        max_amp = avail_h * 0.44

        pad_x = w * 0.06
        usable_w = max(80.0, w - 2.0 * pad_x)
        xs = pad_x + self._t * usable_w

        # All waves flow in one coherent direction; kicks surge the forward speed
        energy = float(np.mean(self._band_envs))
        bass_punch = float(self._punch[0])
        self._phase += 0.055 + energy * 0.065 + bass_punch * 0.06

        # 4 ribbons: (color_rgb, freq_cycles, speed_mult, phase_offset, band_idx, amp_weight)
        # All speed_mults are positive so waves glide together instead of cancelling out
        ribbons = [
            ((255, 42, 42),  2.0, 0.90, 0.00, 0, 1.15),  # Red    (Bass)
            ((255, 208, 25), 2.5, 1.05, 1.40, 1, 0.98),  # Yellow (Low-Mid)
            ((30, 225, 115), 3.0, 1.20, 2.85, 2, 0.94),  # Green  (High-Mid)
            ((35, 165, 255), 3.5, 1.35, 4.30, 3, 1.00),  # Blue   (Treble)
        ]

        painter.save()
        if frame.dark_mode:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)

        for (r, g, b), freq, spd, offset, b_idx, weight in ribbons:
            env_val = float(self._band_envs[b_idx])
            punch_val = float(self._punch[b_idx])

            # Expand dynamic range: quiet parts stay sleek, hits launch tall
            driven = min(1.25, (env_val ** 1.25) * 0.95 + punch_val * 0.65)
            amp = max_amp * weight * (0.04 + 0.96 * driven)

            # Clean unidirectional traveling wave (no counter-propagating cancellation)
            p = self._phase * spd + offset
            y_norm = np.sin(self._t * freq * 2.0 * math.pi - p)
            ys = cy - y_norm * self._env * amp

            crest = QPainterPath()
            crest.moveTo(float(xs[0]), float(ys[0]))
            for i in range(1, self._n_pts):
                crest.lineTo(float(xs[i]), float(ys[i]))

            fill = QPainterPath(crest)
            fill.lineTo(float(xs[-1]), cy)
            fill.lineTo(float(xs[0]), cy)
            fill.closeSubpath()

            grad = QLinearGradient(0.0, cy - max_amp, 0.0, cy + max_amp)
            peak_alpha = int(min(185, (110 if frame.dark_mode else 120) + punch_val * 70))
            grad.setColorAt(0.0, QColor(r, g, b, peak_alpha))
            grad.setColorAt(0.5, QColor(r, g, b, 10))
            grad.setColorAt(1.0, QColor(r, g, b, peak_alpha))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            painter.drawPath(fill)

            # Layered neon stroke (brightens slightly on transient hits)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            glow_boost = 1.0 + min(0.5, punch_val * 0.6)
            if frame.dark_mode:
                strokes = ((11.0 * glow_boost, 28), (5.0 * glow_boost, 78), (2.4, 245))
            else:
                strokes = ((6.0, 45), (2.3, 230))

            for stroke_w, alpha in strokes:
                pen = QPen(
                    QColor(r, g, b, alpha),
                    stroke_w,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
                painter.setPen(pen)
                painter.drawPath(crest)

        painter.restore()