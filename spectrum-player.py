import os
import sys
import math
import threading
import numpy as np
import sounddevice as sd
import soundfile as sf

from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import (
    QPainter, QColor, QLinearGradient, QPen, QBrush,
    QFont, QKeySequence, QShortcut, QDragEnterEvent, QDropEvent
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QSlider, QLabel, QListWidget, QFileDialog,
    QSplitter, QFrame, QComboBox
)

SUPPORTED_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".aiff", ".aif"}


class AudioEngine:
    """Low-latency native audio engine using PortAudio (CoreAudio / WASAPI)."""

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
        """Returns the most recent mono audio window for FFT/waveform rendering."""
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
    """60 FPS hardware-friendly QPainter visualizer with 3 modes."""

    def __init__(self, engine: AudioEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.mode = "Spectrum Bars"
        self.num_bars = 56
        self.levels = np.zeros(self.num_bars, dtype=np.float32)
        self.peaks = np.zeros(self.num_bars, dtype=np.float32)
        self.waveform = np.zeros(512, dtype=np.float32)
        self.window = np.hanning(2048).astype(np.float32)
        self.setMinimumHeight(280)

    def update_frame(self):
        samples = self.engine.get_samples(2048)
        self.waveform = samples[-512:]

        # Logarithmic FFT binning for balanced bass/mid/treble response
        fft = np.abs(np.fft.rfft(samples * self.window))
        sr = self.engine.samplerate
        freqs = np.fft.rfftfreq(len(samples), d=1.0 / sr)

        edges = np.geomspace(35, min(16000, sr / 2 - 1), self.num_bars + 1)
        new_levels = np.zeros(self.num_bars, dtype=np.float32)

        for i in range(self.num_bars):
            mask = (freqs >= edges[i]) & (freqs < edges[i + 1])
            if np.any(mask):
                mag = np.mean(fft[mask])
                # Log-scale compression so quiet and loud passages both look great
                val = math.log1p(mag * 1.8) / 4.2
                new_levels[i] = min(1.0, val)

        # Smooth attack/decay
        for i in range(self.num_bars):
            if new_levels[i] > self.levels[i]:
                self.levels[i] = self.levels[i] * 0.35 + new_levels[i] * 0.65
            else:
                self.levels[i] = self.levels[i] * 0.84 + new_levels[i] * 0.16

            if self.levels[i] >= self.peaks[i]:
                self.peaks[i] = self.levels[i]
            else:
                self.peaks[i] = max(0.0, self.peaks[i] - 0.012)

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()

        # Background gradient
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#0d1017"))
        bg.setColorAt(1.0, QColor("#151a26"))
        painter.fillRect(0, 0, w, h, bg)

        if self.mode == "Spectrum Bars":
            self._draw_bars(painter, w, h)
        elif self.mode == "Waveform":
            self._draw_waveform(painter, w, h)
        elif self.mode == "Radial Pulse":
            self._draw_radial(painter, w, h)

    def _draw_bars(self, painter: QPainter, w: int, h: int):
        margin = 24
        usable_w = w - 2 * margin
        usable_h = h - 2 * margin
        gap = 4
        bar_w = max(2.0, (usable_w - gap * (self.num_bars - 1)) / self.num_bars)

        grad = QLinearGradient(0, h - margin, 0, margin)
        grad.setColorAt(0.0, QColor("#3b82f6"))
        grad.setColorAt(0.55, QColor("#8b5cf6"))
        grad.setColorAt(1.0, QColor("#ec4899"))

        painter.setPen(Qt.PenStyle.NoPen)

        for i in range(self.num_bars):
            x = margin + i * (bar_w + gap)
            bar_h = max(3.0, self.levels[i] * usable_h)
            y = h - margin - bar_h

            painter.setBrush(QBrush(grad))
            painter.drawRoundedRect(QRectF(x, y, bar_w, bar_h), 3, 3)

            # Falling peak cap
            peak_y = h - margin - (self.peaks[i] * usable_h) - 4
            painter.setBrush(QBrush(QColor("#f8fafc")))
            painter.drawRoundedRect(QRectF(x, min(peak_y, h - margin - 3), bar_w, 3), 1.5, 1.5)

    def _draw_waveform(self, painter: QPainter, w: int, h: int):
        mid_y = h / 2.0
        n = len(self.waveform)
        step = w / max(1, n - 1)

        # Subtle center line
        painter.setPen(QPen(QColor(255, 255, 255, 25), 1))
        painter.drawLine(0, int(mid_y), w, int(mid_y))

        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, QColor("#06b6d4"))
        grad.setColorAt(0.5, QColor("#8b5cf6"))
        grad.setColorAt(1.0, QColor("#ec4899"))

        # Soft glow pass + sharp core pass
        for width, alpha in [(6, 60), (2.2, 255)]:
            pen = QPen(QBrush(grad), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setOpacity(alpha / 255.0)
            prev = QPointF(0, mid_y)
            for i, sample in enumerate(self.waveform):
                pt = QPointF(i * step, mid_y - sample * (h * 0.42))
                if i > 0:
                    painter.drawLine(prev, pt)
                prev = pt
        painter.setOpacity(1.0)

    def _draw_radial(self, painter: QPainter, w: int, h: int):
        cx, cy = w / 2.0, h / 2.0
        bass = float(np.mean(self.levels[:8]))
        base_r = min(w, h) * 0.18 + bass * 22.0
        max_len = min(w, h) * 0.28

        # Center pulse ring
        painter.setPen(QPen(QColor("#8b5cf6"), 2))
        painter.setBrush(QBrush(QColor(139, 92, 246, 35)))
        painter.drawEllipse(QPointF(cx, cy), base_r, base_r)

        for i in range(self.num_bars):
            angle = (i / self.num_bars) * 2 * math.pi - math.pi / 2
            length = 6.0 + self.levels[i] * max_len

            x1 = cx + math.cos(angle) * (base_r + 6)
            y1 = cy + math.sin(angle) * (base_r + 6)
            x2 = cx + math.cos(angle) * (base_r + 6 + length)
            y2 = cy + math.sin(angle) * (base_r + 6 + length)

            hue = int((200 + (i / self.num_bars) * 130) % 360)
            color = QColor.fromHsv(hue, 210, 250)
            pen = QPen(color, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))


class AuraPlayer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AURA — Native Music Player")
        self.resize(980, 620)
        self.setAcceptDrops(True)

        self.engine = AudioEngine()
        self.playlist: list[str] = []
        self.current_index: int = -1
        self.is_seeking: bool = False

        self._build_ui()
        self._apply_styles()
        self._setup_shortcuts()

        # 60 FPS visualizer & transport UI loop
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Top Bar
        top_bar = QHBoxLayout()
        title = QLabel("AURA")
        title.setFont(QFont("SansSerif", 16, QFont.Weight.Bold))
        title.setStyleSheet("color: #f8fafc; letter-spacing: 3px;")

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Spectrum Bars", "Waveform", "Radial Pulse"])
        self.mode_combo.currentTextChanged.connect(self._change_viz_mode)

        add_files_btn = QPushButton("+ Add Audio")
        add_files_btn.clicked.connect(self._open_files)

        add_folder_btn = QPushButton("+ Add Folder")
        add_folder_btn.clicked.connect(self._open_folder)

        top_bar.addWidget(title)
        top_bar.addStretch()
        top_bar.addWidget(QLabel("Visualizer:"))
        top_bar.addWidget(self.mode_combo)
        top_bar.addWidget(add_files_btn)
        top_bar.addWidget(add_folder_btn)
        root.addLayout(top_bar)

        # Main Area: Visualizer + Playlist Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.visualizer = VisualizerWidget(self.engine)
        viz_frame = QFrame()
        viz_frame.setObjectName("Card")
        viz_layout = QVBoxLayout(viz_frame)
        viz_layout.setContentsMargins(0, 0, 0, 0)
        viz_layout.addWidget(self.visualizer)

        playlist_frame = QFrame()
        playlist_frame.setObjectName("Card")
        pl_layout = QVBoxLayout(playlist_frame)
        pl_layout.setContentsMargins(10, 10, 10, 10)
        pl_header = QLabel("PLAYLIST  (Drag & drop audio files)")
        pl_header.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold;")
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_track_double_click)
        pl_layout.addWidget(pl_header)
        pl_layout.addWidget(self.list_widget)

        splitter.addWidget(viz_frame)
        splitter.addWidget(playlist_frame)
        splitter.setSizes([660, 280])
        root.addWidget(splitter, stretch=1)

        # Now Playing + Seek Bar
        self.track_label = QLabel("No track loaded — drop MP3, FLAC, WAV, or OGG files here")
        self.track_label.setStyleSheet("color: #e2e8f0; font-size: 13px; font-weight: 600;")
        root.addWidget(self.track_label)

        seek_row = QHBoxLayout()
        self.time_cur = QLabel("0:00")
        self.time_tot = QLabel("0:00")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "is_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_release)

        seek_row.addWidget(self.time_cur)
        seek_row.addWidget(self.seek_slider)
        seek_row.addWidget(self.time_tot)
        root.addLayout(seek_row)

        # Transport Controls
        controls = QHBoxLayout()
        self.prev_btn = QPushButton("⏮")
        self.play_btn = QPushButton("▶")
        self.play_btn.setObjectName("PrimaryBtn")
        self.next_btn = QPushButton("⏭")

        self.prev_btn.clicked.connect(self._prev_track)
        self.play_btn.clicked.connect(self._toggle_play)
        self.next_btn.clicked.connect(self._next_track)

        vol_label = QLabel("Vol")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(130)
        self.vol_slider.valueChanged.connect(lambda v: self.engine.set_volume(v / 100.0))

        controls.addStretch()
        controls.addWidget(self.prev_btn)
        controls.addWidget(self.play_btn)
        controls.addWidget(self.next_btn)
        controls.addStretch()
        controls.addWidget(vol_label)
        controls.addWidget(self.vol_slider)
        root.addLayout(controls)

    def _apply_styles(self):
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #0b0e14;
                color: #cbd5e1;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }
            #Card {
                background-color: #111622;
                border: 1px solid #1e293b;
                border-radius: 10px;
            }
            QPushButton {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 13px;
            }
            QPushButton:hover { background-color: #334155; }
            #PrimaryBtn {
                background-color: #7c3aed;
                border-color: #8b5cf6;
                font-size: 15px;
                min-width: 52px;
            }
            #PrimaryBtn:hover { background-color: #8b5cf6; }
            QComboBox {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 5px 10px;
                color: #f1f5f9;
            }
            QListWidget {
                background-color: transparent;
                border: none;
                outline: none;
            }
            QListWidget::item {
                padding: 8px;
                border-radius: 6px;
            }
            QListWidget::item:selected {
                background-color: #312e81;
                color: #ffffff;
            }
            QSlider::groove:horizontal {
                height: 5px;
                background: #1e293b;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
                background: #a78bfa;
            }
            QSlider::sub-page:horizontal {
                background: #8b5cf6;
                border-radius: 3px;
            }
        """)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self._toggle_play)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self.engine.seek(self.engine.current_time + 5))
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self.engine.seek(self.engine.current_time - 5))
        QShortcut(QKeySequence(Qt.Key.Key_Up), self, lambda: self.vol_slider.setValue(min(100, self.vol_slider.value() + 5)))
        QShortcut(QKeySequence(Qt.Key.Key_Down), self, lambda: self.vol_slider.setValue(max(0, self.vol_slider.value() - 5)))

    # --- File & Drag-and-Drop Handling ---
    def _add_paths(self, paths: list[str]):
        added = False
        for p in paths:
            if os.path.isdir(p):
                for root_dir, _, files in os.walk(p):
                    for f in sorted(files):
                        full = os.path.join(root_dir, f)
                        if os.path.splitext(full)[1].lower() in SUPPORTED_EXTS:
                            self.playlist.append(full)
                            self.list_widget.addItem(os.path.basename(full))
                            added = True
            elif os.path.splitext(p)[1].lower() in SUPPORTED_EXTS:
                self.playlist.append(p)
                self.list_widget.addItem(os.path.basename(p))
                added = True

        if added and self.current_index == -1:
            self._play_index(0)

    def _open_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Audio Files", "",
            "Audio Files (*.mp3 *.wav *.flac *.ogg *.aiff *.aif)"
        )
        if files:
            self._add_paths(files)

    def _open_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Music Folder")
        if folder:
            self._add_paths([folder])

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self._add_paths(paths)

    # --- Playback Controls ---
    def _play_index(self, index: int):
        if not (0 <= index < len(self.playlist)):
            return
        self.current_index = index
        path = self.playlist[index]
        self.list_widget.setCurrentRow(index)
        try:
            self.engine.load(path)
            self.engine.play()
            self.track_label.setText(os.path.basename(path))
            self.play_btn.setText("⏸")
        except Exception as e:
            self.track_label.setText(f"Could not load file: {e}")

    def _on_track_double_click(self):
        self._play_index(self.list_widget.currentRow())

    def _toggle_play(self):
        if self.current_index == -1 and self.playlist:
            self._play_index(0)
            return
        self.engine.toggle()
        self.play_btn.setText("⏸" if self.engine.is_playing else "▶")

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
        self.is_seeking = False

    def _change_viz_mode(self, mode: str):
        self.visualizer.mode = mode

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
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AuraPlayer()
    window.show()
    sys.exit(app.exec())