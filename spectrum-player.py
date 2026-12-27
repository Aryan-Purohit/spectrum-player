import os
import sys
import math
import base64
import ctypes
import threading
import numpy as np
import sounddevice as sd
import soundfile as sf
from visualizers import AudioFrame, BaseVisualizer, get_visualizer_names, create_visualizer #Importing visualizer library
from media_controls import MediaController

try:
    import mutagen
    from mutagen.flac import Picture
    HAS_MUTAGEN = True
except ImportError:
    HAS_MUTAGEN = False

from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF, QSize
from PyQt6.QtGui import (
    QPainter, QPainterPath, QColor, QLinearGradient, QPen, QBrush,
    QFont, QPixmap, QIcon, QPolygonF, QKeySequence, QShortcut,
    QDragEnterEvent, QDropEvent
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QSlider, QLabel, QListWidget, QFileDialog,
    QSplitter, QFrame, QComboBox, QSizePolicy
)

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_SYSTEMBACKDROP_TYPE = 38

DWMSBT_TRANSIENTWINDOW = 3  # Acrylic
DWMSBT_TABBEDWINDOW = 4     # Mica Alt

SUPPORTED_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".aiff", ".aif"}

def resource_path(relative_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative_path)

def is_system_dark_mode(app: QApplication) -> bool:
    """Detects OS dark mode via Qt 6.5+ ColorScheme, with Windows/macOS fallbacks."""
    try:
        scheme = app.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except AttributeError:
        pass

    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return value == 0
        except Exception:
            return True
    return True


def apply_windows_mica(hwnd: int, dark: bool = True, backdrop_type: int = 2) -> bool:
    """
    Applies native Windows 11 Mica / Mica Alt / Acrylic via dwmapi.dll.
    backdrop_type: 2 = Mica, 3 = Acrylic, 4 = Mica Alt
    """
    if sys.platform != "win32":
        return False
    try:
        ver = sys.getwindowsversion()
        if ver.build < 22000:
            return False

        dwmapi = ctypes.windll.dwmapi

        class MARGINS(ctypes.Structure):
            _fields_ = [
                ("cxLeftWidth", ctypes.c_int),
                ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int),
                ("cyBottomHeight", ctypes.c_int),
            ]

        margins = MARGINS(-1, -1, -1, -1)
        dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))

        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        dark_val = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(dark_val), ctypes.sizeof(dark_val)
        )

        if ver.build >= 22621:
            DWMWA_SYSTEMBACKDROP_TYPE = 38
            backdrop = ctypes.c_int(backdrop_type)
            dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_SYSTEMBACKDROP_TYPE,
                ctypes.byref(backdrop), ctypes.sizeof(backdrop)
            )
        else:
            DWMWA_MICA_EFFECT = 1029
            mica_val = ctypes.c_int(1)
            dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_MICA_EFFECT,
                ctypes.byref(mica_val), ctypes.sizeof(mica_val)
            )
        return True
    except Exception:
        return False


def make_transport_icon(kind: str, dark: bool = True, size: int = 24) -> QIcon:
    """Draws razor-sharp 4x HiDPI Fluent vector icons."""
    dpr = 4.0
    px = int(size * dpr)
    pm = QPixmap(px, px)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#ffffff") if dark else QColor("#000000")
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(color))

    s = float(size)
    if kind == "play":
        poly = QPolygonF([
            QPointF(s * 0.28, s * 0.16),
            QPointF(s * 0.84, s * 0.50),
            QPointF(s * 0.28, s * 0.84),
        ])
        painter.drawPolygon(poly)
    elif kind == "pause":
        bar_w = s * 0.17
        bar_h = s * 0.64
        y = s * 0.18
        painter.drawRoundedRect(QRectF(s * 0.24, y, bar_w, bar_h), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(s * 0.59, y, bar_w, bar_h), 1.5, 1.5)
    elif kind == "prev":
        painter.drawRoundedRect(QRectF(s * 0.20, s * 0.22, s * 0.11, s * 0.56), 1.0, 1.0)
        poly = QPolygonF([
            QPointF(s * 0.80, s * 0.22),
            QPointF(s * 0.34, s * 0.50),
            QPointF(s * 0.80, s * 0.78),
        ])
        painter.drawPolygon(poly)
    elif kind == "next":
        poly = QPolygonF([
            QPointF(s * 0.20, s * 0.22),
            QPointF(s * 0.66, s * 0.50),
            QPointF(s * 0.20, s * 0.78),
        ])
        painter.drawPolygon(poly)
        painter.drawRoundedRect(QRectF(s * 0.69, s * 0.22, s * 0.11, s * 0.56), 1.0, 1.0)

    elif kind == "plus":
            c = s / 2.0
            thick = s * 0.12
            length = s * 0.64
            painter.drawRoundedRect(QRectF(c - length / 2.0, c - thick / 2.0, length, thick), 1.0, 1.0)
            painter.drawRoundedRect(QRectF(c - thick / 2.0, c - length / 2.0, thick, length), 1.0, 1.0)

    painter.end()
    return QIcon(pm)


def extract_metadata(filepath: str) -> tuple[str, str, bytes | None]:
    """Extracts (title, artist, cover_art_bytes) from MP3, FLAC, or OGG files."""
    fallback_title = os.path.splitext(os.path.basename(filepath))[0]
    title, artist, art_bytes = fallback_title, "Unknown artist", None

    if not HAS_MUTAGEN:
        return title, artist, art_bytes

    try:
        audio = mutagen.File(filepath)
        if audio is None:
            return title, artist, art_bytes

        if audio.tags:
            for key in ("TIT2", "title", "TITLE"):
                if key in audio.tags:
                    val = audio.tags[key]
                    title = str(val[0] if isinstance(val, list) else val).replace("\x00", ", ")
                    break
            for key in ("TPE1", "artist", "ARTIST"):
                if key in audio.tags:
                    val = audio.tags[key]
                    if isinstance(val, list):
                        artist = ", ".join(str(v).replace("\x00", ", ") for v in val)
                    else:
                        artist = str(val).replace("\x00", ", ")
                    break

            for key in audio.tags.keys():
                if key.startswith("APIC"):
                    art_bytes = audio.tags[key].data
                    break

            if art_bytes is None and "metadata_block_picture" in audio.tags:
                raw = base64.b64decode(audio.tags["metadata_block_picture"][0])
                pic = Picture(raw)
                art_bytes = pic.data

        if art_bytes is None and hasattr(audio, "pictures") and audio.pictures:
            art_bytes = audio.pictures[0].data

    except Exception:
        pass

    return title, artist, art_bytes


def make_rounded_pixmap(data: bytes | None, size: int = 52, radius: int = 6, dark: bool = True) -> QPixmap:
    """Creates a crisp 4x HiDPI rounded-corner album art pixmap or vector placeholder."""
    dpr = 4.0
    px = int(size * dpr)
    out = QPixmap(px, px)
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.GlobalColor.transparent)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.setClipPath(path)

    loaded = False
    if data:
        src = QPixmap()
        if src.loadFromData(data):
            scaled = src.scaled(
                px, px,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation
            )
            x = (scaled.width() - px) // 2
            y = (scaled.height() - px) // 2
            painter.drawPixmap(QRectF(0, 0, size, size), scaled, QRectF(x, y, px, px))
            loaded = True

    if not loaded:
        bg = QColor(255, 255, 255, 18) if dark else QColor(0, 0, 0, 14)
        fg = QColor(255, 255, 255, 130) if dark else QColor(0, 0, 0, 115)
        painter.fillRect(QRectF(0, 0, size, size), bg)

        # Crisp vector eighth-note icon
        s = float(size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fg))
        painter.drawEllipse(QPointF(s * 0.42, s * 0.66), s * 0.085, s * 0.068)

        pen = QPen(fg, s * 0.045, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        stem = QPainterPath()
        stem.moveTo(s * 0.49, s * 0.64)
        stem.lineTo(s * 0.49, s * 0.28)
        stem.cubicTo(s * 0.62, s * 0.30, s * 0.66, s * 0.39, s * 0.60, s * 0.46)
        painter.drawPath(stem)

    painter.end()
    return out


class AudioEngine:
    """Low-latency native audio engine using PortAudio (WASAPI / CoreAudio)."""

    def __init__(self):
        self.data: np.ndarray | None = None
        self.samplerate: int = 44100
        self.channels: int = 2
        self.pos: int = 0
        self.volume: float = 0.8
        self.is_playing: bool = False
        self.track_finished: bool = False
        self._lock = threading.Lock()
        self._stream: sd.OutputStream | None = None

    def load(self, filepath: str) -> None:
        self.stop_stream()
        data, sr = sf.read(filepath, dtype="float32", always_2d=True)
        with self._lock:
            self.data = data
            self.samplerate = sr
            self.channels = data.shape[1]
            self.pos = 0
            self.track_finished = False
            self.is_playing = False
        self._start_stream()

    def _start_stream(self) -> None:
        self._stream = sd.OutputStream(
            samplerate=self.samplerate,
            channels=self.channels,
            dtype="float32",
            blocksize=1024,
            callback=self._callback,
        )
        self._stream.start()

    def stop_stream(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def _callback(self, outdata, frames, time_info, status):
        with self._lock:
            if not self.is_playing or self.data is None:
                outdata.fill(0)
                return

            end = self.pos + frames
            chunk = self.data[self.pos:end]
            n = len(chunk)

            if n < frames:
                outdata[:n] = chunk * self.volume
                outdata[n:].fill(0)
                self.pos = len(self.data)
                self.is_playing = False
                self.track_finished = True
            else:
                outdata[:] = chunk * self.volume
                self.pos = end

    def play(self):
        with self._lock:
            if self.data is not None:
                if self.pos >= len(self.data):
                    self.pos = 0
                self.track_finished = False
                self.is_playing = True

    def pause(self):
        with self._lock:
            self.is_playing = False

    def toggle(self):
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def seek(self, seconds: float):
        with self._lock:
            if self.data is not None:
                target = int(seconds * self.samplerate)
                self.pos = max(0, min(target, len(self.data) - 1))
                self.track_finished = False

    def set_volume(self, vol: float):
        with self._lock:
            self.volume = max(0.0, min(1.0, vol))

    @property
    def duration(self) -> float:
        if self.data is None:
            return 0.0
        return len(self.data) / self.samplerate

    @property
    def current_time(self) -> float:
        if self.data is None:
            return 0.0
        return self.pos / self.samplerate

    def get_samples(self, size: int = 2048) -> np.ndarray:
        if self.data is None or not self.is_playing:
            return np.zeros(size, dtype=np.float32)

        pos = self.pos
        start = max(0, pos - size)
        chunk = self.data[start:pos]
        if len(chunk) == 0:
            return np.zeros(size, dtype=np.float32)

        mono = chunk.mean(axis=1) * self.volume
        if len(mono) < size:
            mono = np.pad(mono, (size - len(mono), 0))
        return mono


class VisualizerWidget(QWidget):
    """60 FPS host canvas that feeds AudioFrame snapshots to the active visualizer plugin."""

    def __init__(self, engine: AudioEngine, dark_mode: bool = True, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.dark_mode = dark_mode
        self.num_bars = 56
        self.levels = np.zeros(self.num_bars, dtype=np.float32)
        self.peaks = np.zeros(self.num_bars, dtype=np.float32)
        self.window = np.hanning(2048).astype(np.float32)
        self.track_title = ""
        self.track_artist = ""

        names = get_visualizer_names()
        self.active_viz: BaseVisualizer = create_visualizer(names[0])
        self._last_frame = AudioFrame(
            samples=np.zeros(2048, dtype=np.float32),
            waveform=np.zeros(512, dtype=np.float32),
            levels=self.levels,
            peaks=self.peaks,
            bass=0.0, mid=0.0, treble=0.0,
            samplerate=44100,
            dark_mode=dark_mode,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumHeight(300)

    def set_visualizer(self, name: str) -> None:
        self.active_viz = create_visualizer(name)
        self.active_viz.reset()
        self.update()

    def update_frame(self):
        samples = self.engine.get_samples(2048)
        # Normalize FFT by window sum so magnitudes stay in [0.0, 1.0]
        fft = np.abs(np.fft.rfft(samples * self.window)) / (np.sum(self.window) * 0.5)
        sr = self.engine.samplerate
        freqs = np.fft.rfftfreq(len(samples), d=1.0 / sr)

        edges = np.geomspace(35, min(16000, sr / 2 - 1), self.num_bars + 1)
        new_levels = np.zeros(self.num_bars, dtype=np.float32)

        for i in range(self.num_bars):
            mask = (freqs >= edges[i]) & (freqs < edges[i + 1])
            center_freq = 0.5 * (edges[i] + edges[i + 1])
            if np.any(mask):
                mag = float(np.mean(fft[mask]))
            else:
                mag = float(np.interp(center_freq, freqs, fft))

            # Convert to dBFS and apply subtle pink-noise tilt (+3 dB/octave relative to 1 kHz)
            db = 20.0 * math.log10(mag + 1e-7)
            tilt_db = 3.0 * math.log2(center_freq / 1000.0)
            adjusted_db = db + tilt_db

            # Map -62 dB (silence) .. -10 dB (loud peak) -> [0.0, 1.0]
            val = (adjusted_db + 62.0) / 52.0
            new_levels[i] = max(0.0, min(1.0, val))

        for i in range(self.num_bars):
            if new_levels[i] > self.levels[i]:
                self.levels[i] = self.levels[i] * 0.35 + new_levels[i] * 0.65
            else:
                self.levels[i] = self.levels[i] * 0.84 + new_levels[i] * 0.16

            if self.levels[i] >= self.peaks[i]:
                self.peaks[i] = self.levels[i]
            else:
                self.peaks[i] = max(0.0, self.peaks[i] - 0.012)

        self._last_frame = AudioFrame(
            samples=samples,
            waveform=samples[-512:],
            levels=self.levels,
            peaks=self.peaks,
            bass=float(np.mean(self.levels[:10])),
            mid=float(np.mean(self.levels[10:34])),
            treble=float(np.mean(self.levels[34:])),
            samplerate=sr,
            dark_mode=self.dark_mode,
            title=self.track_title,
            artist=self.track_artist,
        )
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        wash = QColor(0, 0, 0, 36) if self.dark_mode else QColor(255, 255, 255, 65)
        painter.fillRect(0, 0, w, h, wash)

        self._last_frame.dark_mode = self.dark_mode
        self.active_viz.render(painter, w, h, self._last_frame)

        title_color = QColor(255, 255, 255, 235) if self.dark_mode else QColor(20, 20, 20, 225)
        painter.setPen(title_color)
        font = QFont("Segoe UI Variable", 18, QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        painter.setFont(font)
        painter.drawText(QRectF(0, 14, w, 36), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "")

class FluentSlider(QSlider):
    """Windows 11 WinUI-style slider with a true antialiased circular thumb."""

    def __init__(self, orientation=Qt.Orientation.Horizontal, dark_mode: bool = True, parent=None):
        super().__init__(orientation, parent)
        self.dark_mode = dark_mode
        self._hovered = False
        self.setFixedHeight(22)
        self.setMouseTracking(True)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cy = h / 2.0
        outer_r = 9.0
        inner_r = 5.5 if self._hovered else 4.8
        track_h = 4.0

        span = max(1, self.maximum() - self.minimum())
        ratio = (self.value() - self.minimum()) / span
        thumb_x = outer_r + ratio * max(0.0, w - 2 * outer_r)

        accent = QColor("#60cdff") if self.dark_mode else QColor("#0067c0")
        groove = QColor(255, 255, 255, 48) if self.dark_mode else QColor(0, 0, 0, 38)
        outer_col = QColor("#454545") if self.dark_mode else QColor("#ffffff")
        ring_border = QColor(255, 255, 255, 28) if self.dark_mode else QColor(0, 0, 0, 28)

        painter.setPen(Qt.PenStyle.NoPen)

        # Inactive groove
        painter.setBrush(QBrush(groove))
        painter.drawRoundedRect(QRectF(outer_r, cy - track_h / 2.0, w - 2 * outer_r, track_h), 2.0, 2.0)

        # Active fill
        painter.setBrush(QBrush(accent))
        painter.drawRoundedRect(QRectF(outer_r, cy - track_h / 2.0, max(0.0, thumb_x - outer_r), track_h), 2.0, 2.0)

        # Outer thumb circle
        painter.setPen(QPen(ring_border, 1.0))
        painter.setBrush(QBrush(outer_col))
        painter.drawEllipse(QPointF(thumb_x, cy), outer_r, outer_r)

        # Inner accent dot
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawEllipse(QPointF(thumb_x, cy), inner_r, inner_r)

class SpectrumPlayer(QMainWindow):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.setWindowTitle("Spectrum")
        self.resize(1020, 650)
        self.setAcceptDrops(True)

        self.dark_mode = is_system_dark_mode(app)
        self.backdrop_type = DWMSBT_TABBEDWINDOW if self.dark_mode else DWMSBT_TRANSIENTWINDOW
        self.mica_active = False

        if sys.platform == "win32" and sys.getwindowsversion().build >= 22000:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.mica_active = apply_windows_mica(int(self.winId()), dark=self.dark_mode, backdrop_type=self.backdrop_type)

        self.engine = AudioEngine()
        self.playlist: list[str] = []
        self.current_index: int = -1
        self.current_art_bytes: bytes | None = None
        self.is_seeking: bool = False

        self._build_ui()
        self._apply_mica_styles()
        self._refresh_transport_icons()
        self._setup_shortcuts()

        self.media_controls = MediaController(self)
        self.media_controls.play_requested.connect(self._play)
        self.media_controls.pause_requested.connect(self._pause)
        self.media_controls.toggle_requested.connect(self._toggle_play)
        self.media_controls.next_requested.connect(self._next_track)
        self.media_controls.prev_requested.connect(self._prev_track)
        self.media_controls.seek_requested.connect(self._seek_to)

        if hasattr(app.styleHints(), "colorSchemeChanged"):
            app.styleHints().colorSchemeChanged.connect(self._on_system_theme_changed)

        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start()

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("RootContainer")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        # Top Command Bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        top_bar.addStretch()

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(get_visualizer_names())
        self.mode_combo.currentTextChanged.connect(self._change_viz_mode)

        add_files_btn = QPushButton("Open files")
        add_files_btn.clicked.connect(self._open_files)

        add_folder_btn = QPushButton("Open folder")
        add_folder_btn.clicked.connect(self._open_folder)

        top_bar.addWidget(self.mode_combo)
        top_bar.addWidget(add_files_btn)
        top_bar.addWidget(add_folder_btn)
        root.addLayout(top_bar)

        # Main Layered Cards (Visualizer + Playlist)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(8)

        self.visualizer = VisualizerWidget(self.engine, dark_mode=self.dark_mode)
        viz_card = QFrame()
        viz_card.setObjectName("MicaCard")
        viz_layout = QVBoxLayout(viz_card)
        viz_layout.setContentsMargins(1, 1, 1, 1)
        viz_layout.addWidget(self.visualizer)

        playlist_card = QFrame()
        playlist_card.setObjectName("MicaCard")
        pl_layout = QVBoxLayout(playlist_card)
        pl_layout.setContentsMargins(12, 12, 12, 12)
        pl_layout.setSpacing(8)

        pl_header_row = QHBoxLayout()
        pl_header_row.setContentsMargins(0, 0, 0, 0)

        pl_header = QLabel("Play queue")
        pl_header.setObjectName("SectionHeader")

        self.add_to_queue_btn = QPushButton()
        self.add_to_queue_btn.setFixedSize(26, 26)
        self.add_to_queue_btn.setIconSize(QSize(14, 14))
        self.add_to_queue_btn.setToolTip("Add songs to current queue")
        self.add_to_queue_btn.setStyleSheet("padding: 0px;")
        self.add_to_queue_btn.clicked.connect(self._append_files)

        pl_header_row.addWidget(pl_header)
        pl_header_row.addStretch()
        pl_header_row.addWidget(self.add_to_queue_btn)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_track_double_click)
        pl_layout.addLayout(pl_header_row)
        pl_layout.addWidget(self.list_widget)

        splitter.addWidget(viz_card)
        splitter.addWidget(playlist_card)
        splitter.setSizes([700, 280])
        root.addWidget(splitter, stretch=1)

        # Bottom Transport Deck
        deck = QFrame()
        deck.setObjectName("MicaDeck")
        deck_layout = QVBoxLayout(deck)
        deck_layout.setContentsMargins(16, 12, 16, 12)
        deck_layout.setSpacing(10)

        # Seek Row
        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.time_cur = QLabel("0:00")
        self.time_cur.setObjectName("TimeLabel")
        self.time_tot = QLabel("0:00")
        self.time_tot.setObjectName("TimeLabel")
        self.time_tot.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.seek_slider = FluentSlider(Qt.Orientation.Horizontal, dark_mode=self.dark_mode)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "is_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_release)

        seek_row.addWidget(self.time_cur)
        seek_row.addWidget(self.seek_slider)
        seek_row.addWidget(self.time_tot)
        deck_layout.addLayout(seek_row)

        # Bottom Row: [Album Art + Track Info]  [Transport Controls]  [Volume]
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(12)

        self.art_label = QLabel()
        self.art_label.setFixedSize(52, 52)
        self.art_label.setPixmap(make_rounded_pixmap(None, 52, 6, self.dark_mode))

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        text_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.track_label = QLabel("Drop MP3, FLAC, WAV, or OGG files")
        self.track_label.setObjectName("TrackTitle")
        self.track_label.setMaximumWidth(280)
        self.artist_label = QLabel("Ready to play")
        self.artist_label.setObjectName("ArtistSubtitle")
        self.artist_label.setMaximumWidth(280)
        text_col.addWidget(self.track_label)
        text_col.addWidget(self.artist_label)

        meta_row.addWidget(self.art_label)
        meta_row.addLayout(text_col)

        # Center: Minimal transparent vector icon buttons
        controls_row = QHBoxLayout()
        controls_row.setSpacing(10)

        self.prev_btn = QPushButton()
        self.prev_btn.setObjectName("IconBtn")
        self.prev_btn.setFixedSize(36, 36)
        self.prev_btn.setIconSize(QSize(18, 18))

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayIconBtn")
        self.play_btn.setFixedSize(42, 42)
        self.play_btn.setIconSize(QSize(24, 24))

        self.next_btn = QPushButton()
        self.next_btn.setObjectName("IconBtn")
        self.next_btn.setFixedSize(36, 36)
        self.next_btn.setIconSize(QSize(18, 18))

        self.prev_btn.clicked.connect(self._prev_track)
        self.play_btn.clicked.connect(self._toggle_play)
        self.next_btn.clicked.connect(self._next_track)

        controls_row.addWidget(self.prev_btn)
        controls_row.addWidget(self.play_btn)
        controls_row.addWidget(self.next_btn)

        # Right: Volume (flattened so "Vol" stays pinned right next to the slider)
        right_container = QWidget()
        right_container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        vol_wrap = QHBoxLayout(right_container)
        vol_wrap.setContentsMargins(0, 0, 0, 0)
        vol_wrap.setSpacing(8)

        vol_icon = QLabel("Vol")
        vol_icon.setObjectName("TimeLabel")
        vol_icon.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)

        self.vol_slider = FluentSlider(Qt.Orientation.Horizontal, dark_mode=self.dark_mode)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(115)
        self.vol_slider.valueChanged.connect(lambda v: self.engine.set_volume(v / 100.0))

        vol_wrap.addStretch()
        vol_wrap.addWidget(vol_icon)
        vol_wrap.addWidget(self.vol_slider)

        # Wrap left & right sides in equal-stretch containers so controls stay dead-center
        left_container = QWidget()
        left_container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.addStretch()
        left_container.setLayout(meta_row)

        bottom_row.addWidget(left_container, stretch=1)
        bottom_row.addLayout(controls_row, stretch=0)
        bottom_row.addWidget(right_container, stretch=1)
        deck_layout.addLayout(bottom_row)

        root.addWidget(deck)

    def _refresh_transport_icons(self):
        self.prev_btn.setIcon(make_transport_icon("prev", self.dark_mode, 18))
        self.next_btn.setIcon(make_transport_icon("next", self.dark_mode, 18))
        kind = "pause" if self.engine.is_playing else "play"
        self.play_btn.setIcon(make_transport_icon(kind, self.dark_mode, 24))
        self.add_to_queue_btn.setIcon(make_transport_icon("plus", self.dark_mode, 14))

    def _on_system_theme_changed(self, _scheme=None):
        self.dark_mode = is_system_dark_mode(self.app)
        self.backdrop_type = DWMSBT_TABBEDWINDOW if self.dark_mode else DWMSBT_TRANSIENTWINDOW
        self.visualizer.dark_mode = self.dark_mode
        if self.mica_active:
            apply_windows_mica(int(self.winId()), dark=self.dark_mode, backdrop_type=self.backdrop_type)
        self._apply_mica_styles()
        self._refresh_transport_icons()
        self.art_label.setPixmap(make_rounded_pixmap(self.current_art_bytes, 52, 6, self.dark_mode))
        self.seek_slider.dark_mode = self.dark_mode
        self.vol_slider.dark_mode = self.dark_mode

    def _apply_mica_styles(self):
        if self.dark_mode:
            root_bg = "transparent" if self.mica_active else "#202020"
            fg = "#ffffff"
            fg_sub = "rgba(255, 255, 255, 165)"
            card_bg = "rgba(255, 255, 255, 12)"
            deck_bg = "rgba(255, 255, 255, 15)"
            border = "rgba(255, 255, 255, 20)"
            border_top = "rgba(255, 255, 255, 30)"
            btn_bg = "rgba(255, 255, 255, 15)"
            btn_hover = "rgba(255, 255, 255, 24)"
            btn_press = "rgba(255, 255, 255, 10)"
            icon_hover = "rgba(255, 255, 255, 16)"
            accent = "#60cdff"
            popup_bg = "#2c2c2c"
            groove = "rgba(255, 255, 255, 45)"
            handle_border = "#3a3a3a"
            scroll_handle = "rgba(255, 255, 255, 55)"
        else:
            root_bg = "transparent" if self.mica_active else "#f3f3f3"
            fg = "#1a1a1a"
            fg_sub = "rgba(0, 0, 0, 145)"
            card_bg = "rgba(255, 255, 255, 175)"
            deck_bg = "rgba(255, 255, 255, 195)"
            border = "rgba(0, 0, 0, 18)"
            border_top = "rgba(255, 255, 255, 220)"
            btn_bg = "rgba(255, 255, 255, 185)"
            btn_hover = "rgba(255, 255, 255, 230)"
            btn_press = "rgba(0, 0, 0, 12)"
            icon_hover = "rgba(0, 0, 0, 14)"
            accent = "#0067c0"
            popup_bg = "#f9f9f9"
            groove = "rgba(0, 0, 0, 35)"
            handle_border = "#ffffff"
            scroll_handle = "rgba(0, 0, 0, 60)"

        self.setStyleSheet(f"""
            QMainWindow, #RootContainer {{
                background-color: {root_bg};
                color: {fg};
                font-family: "Segoe UI Variable", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif;
                font-size: 13px;
            }}
            QLabel {{
                background: transparent;
                color: {fg};
            }}
            #SectionHeader {{
                font-size: 13px;
                font-weight: 600;
                color: {fg};
            }}
            #TrackTitle {{
                font-size: 14px;
                font-weight: 600;
                color: {fg};
            }}
            #ArtistSubtitle {{
                font-size: 12px;
                color: {fg_sub};
            }}
            #TimeLabel {{
                font-size: 11px;
                color: {fg_sub};
                min-width: 38px;
            }}
            #MicaCard {{
                background-color: {card_bg};
                border: 1px solid {border};
                border-top: 1px solid {border_top};
                border-radius: 8px;
            }}
            #MicaDeck {{
                background-color: {deck_bg};
                border: 1px solid {border};
                border-top: 1px solid {border_top};
                border-radius: 8px;
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {fg};
                border: 1px solid {border};
                border-top: 1px solid {border_top};
                border-radius: 5px;
                padding: 5px 12px;
                font-size: 13px;
            }}
            QPushButton:hover {{ background-color: {btn_hover}; }}
            QPushButton:pressed {{ background-color: {btn_press}; }}
            /* Flat transparent Mica transport buttons */
            #IconBtn {{
                background-color: transparent;
                border: none;
                border-radius: 18px;
                padding: 0px;
            }}
            #IconBtn:hover {{ background-color: {icon_hover}; }}
            #IconBtn:pressed {{ background-color: {btn_press}; }}
            #PlayIconBtn {{
                background-color: transparent;
                border: none;
                border-radius: 21px;
                padding: 0px;
            }}
            #PlayIconBtn:hover {{ background-color: {icon_hover}; }}
            #PlayIconBtn:pressed {{ background-color: {btn_press}; }}
            QComboBox {{
                background-color: {btn_bg};
                color: {fg};
                border: 1px solid {border};
                border-top: 1px solid {border_top};
                border-radius: 5px;
                padding: 5px 10px;
                min-width: 110px;
            }}
            QComboBox:hover {{ background-color: {btn_hover}; }}
            QComboBox::drop-down {{ border: none; width: 20px; }}
            QComboBox QAbstractItemView {{
                background-color: {popup_bg};
                color: {fg};
                border: 1px solid {border};
                border-radius: 6px;
                selection-background-color: {btn_hover};
                outline: none;
                padding: 4px;
            }}
            QListWidget {{
                background-color: transparent;
                border: none;
                outline: none;
            }}
            QListWidget::item {{
                color: {fg};
                padding: 8px 10px;
                margin: 1px 0px;
                border-radius: 5px;
                border-left: 3px solid transparent;
            }}
            QListWidget::item:hover {{ background-color: {btn_bg}; }}
            QListWidget::item:selected {{
                background-color: {btn_hover};
                color: {fg};
                border-left: 3px solid {accent};
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: {groove};
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: {accent};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: {accent};
                border: 4px solid {handle_border};
                width: 10px;
                height: 10px;
                margin: -7px 0;
                border-radius: 9px;
            }}
            QSplitter::handle {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {scroll_handle}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self._toggle_play)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self.engine.seek(self.engine.current_time + 5))
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self.engine.seek(self.engine.current_time - 5))
        QShortcut(QKeySequence(Qt.Key.Key_Up), self, lambda: self.vol_slider.setValue(min(100, self.vol_slider.value() + 5)))
        QShortcut(QKeySequence(Qt.Key.Key_Down), self, lambda: self.vol_slider.setValue(max(0, self.vol_slider.value() - 5)))

    # --- File & Drag-and-Drop Handling ---
    def _add_paths(self, paths: list[str], replace: bool = False):
        new_files: list[str] = []
        for p in paths:
            if os.path.isdir(p):
                for root_dir, _, files in os.walk(p):
                    for f in sorted(files):
                        full = os.path.join(root_dir, f)
                        if os.path.splitext(full)[1].lower() in SUPPORTED_EXTS:
                            new_files.append(full)
            elif os.path.splitext(p)[1].lower() in SUPPORTED_EXTS:
                new_files.append(p)

        if not new_files:
            return

        if replace:
            self.playlist.clear()
            self.list_widget.clear()
            self.current_index = -1

        existing = {os.path.normpath(x) for x in self.playlist}
        added = False
        for full in new_files:
            norm = os.path.normpath(full)
            if norm not in existing:
                existing.add(norm)
                self.playlist.append(full)
                self.list_widget.addItem(os.path.basename(full))
                added = True

        if added and (replace or self.current_index == -1):
            self._play_index(0)

    def _open_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Open Audio Files", "",
            "Audio Files (*.mp3 *.wav *.flac *.ogg *.aiff *.aif)"
        )
        if files:
            self._add_paths(files, replace=True)

    def _open_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Open Music Folder")
        if folder:
            self._add_paths([folder], replace=True)

    def _append_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add Songs to Queue", "",
            "Audio Files (*.mp3 *.wav *.flac *.ogg *.aiff *.aif)"
        )
        if files:
            self._add_paths(files, replace=False)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self._add_paths(paths)

    # --- Playback Controls ---

    def _play(self):
        if self.current_index == -1 and self.playlist:
            self._play_index(0)
            return
        self.engine.play()
        self._refresh_transport_icons()
        self.media_controls.update_playback_state(True, self.engine.current_time, self.engine.duration)

    def _pause(self):
        self.engine.pause()
        self._refresh_transport_icons()
        self.media_controls.update_playback_state(False, self.engine.current_time, self.engine.duration)

    def _seek_to(self, seconds: float):
        self.engine.seek(seconds)
        self.media_controls.update_playback_state(
            self.engine.is_playing, self.engine.current_time, self.engine.duration
        )

    def _play_index(self, index: int):
        if not (0 <= index < len(self.playlist)):
            return
        self.current_index = index
        path = self.playlist[index]
        self.list_widget.setCurrentRow(index)
        try:
            self.engine.load(path)
            self.engine.play()

            title, artist, art_bytes = extract_metadata(path)
            self.visualizer.track_title = title
            self.visualizer.track_artist = artist
            self.current_art_bytes = art_bytes
            self.track_label.setText(title)
            self.artist_label.setText(artist)
            self.art_label.setPixmap(make_rounded_pixmap(art_bytes, 52, 6, self.dark_mode))
            self._refresh_transport_icons()
            self.media_controls.update_metadata(title, artist, self.engine.duration, art_bytes)
            self.media_controls.update_playback_state(True, 0.0, self.engine.duration)
        except Exception as e:
            self.track_label.setText(f"Could not load file: {e}")

    def _on_track_double_click(self):
        self._play_index(self.list_widget.currentRow())

    def _toggle_play(self):
        if self.current_index == -1 and self.playlist:
            self._play_index(0)
            return
        self.engine.toggle()
        self._refresh_transport_icons()
        self.media_controls.update_playback_state(
            self.engine.is_playing, self.engine.current_time, self.engine.duration
        )

    def _next_track(self):
        if self.playlist:
            self._play_index((self.current_index + 1) % len(self.playlist))

    def _prev_track(self):
        if self.playlist:
            self._play_index((self.current_index - 1) % len(self.playlist))

    def _on_seek_release(self):
        dur = self.engine.duration
        if dur > 0:
            self.engine.seek((self.seek_slider.value() / 1000.0) * dur)
            self.media_controls.update_playback_state(
                self.engine.is_playing, self.engine.current_time, dur
            )
        self.is_seeking = False

    def _change_viz_mode(self, mode: str):
        self.visualizer.set_visualizer(mode)

    @staticmethod
    def _fmt_time(sec: float) -> str:
        s = int(max(0, sec))
        return f"{s // 60}:{s % 60:02d}"

    def _on_tick(self):
        self.visualizer.update_frame()

        if self.engine.track_finished:
            self.engine.track_finished = False
            self._next_track()
            return

        dur = self.engine.duration
        cur = self.engine.current_time
        self.time_cur.setText(self._fmt_time(cur))
        self.time_tot.setText(self._fmt_time(dur))

        if not self.is_seeking and dur > 0:
            self.seek_slider.setValue(int((cur / dur) * 1000))

    def closeEvent(self, event):
        self.timer.stop()
        self.engine.stop_stream()
        self.media_controls.shutdown()
        super().closeEvent(event)


if __name__ == "__main__":
    # Ensures Windows taskbar shows your custom icon instead of the Python icon
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("spectrum.music.player")

    app = QApplication(sys.argv)

    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = SpectrumPlayer(app)
    window.show()
    sys.exit(app.exec())