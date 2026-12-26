from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np
from PyQt6.QtGui import QPainter


@dataclass(slots=True)
class AudioFrame:
    """Pre-computed audio analysis snapshot passed to visualizers each frame."""
    samples: np.ndarray      # Raw mono PCM window (2048 floats)
    waveform: np.ndarray     # Recent 512 mono samples for oscilloscope views
    levels: np.ndarray       # Smoothed log-spaced FFT magnitudes [0.0..1.0]
    peaks: np.ndarray        # Falling peak-hold values [0.0..1.0]
    bass: float              # Mean low-frequency energy [0.0..1.0]
    mid: float               # Mean mid-frequency energy [0.0..1.0]
    treble: float            # Mean high-frequency energy [0.0..1.0]
    samplerate: int
    dark_mode: bool
    samplerate: int
    dark_mode: bool
    title: str = ""
    artist: str = ""


class BaseVisualizer(ABC):
    """Base class for all Spectrum visualizers."""
    name: str = "Unnamed"

    def reset(self) -> None:
        """Optional hook called when switching to this visualizer."""
        pass

    @abstractmethod
    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        """Draw one frame onto the translucent visualizer canvas."""
        ...