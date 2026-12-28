# Spectrum

A lightweight, native desktop music player and real-time 60 FPS audio visualizer built with Python and PyQt6, featuring native Windows 11 **Mica Alt** (Dark Mode) and **Acrylic** (Light Mode) styling.

![Spectrum Preview](./docs/preview.gif)

## Features

* **Lossless & Standard Audio Support:** Plays `MP3`, `FLAC`, `WAV`, `OGG`, and `AIFF` via PortAudio (`sounddevice` & `soundfile`) with drag-and-drop file/folder queueing.
* **Native Windows 11 Fluent Design:** Automatically follows your OS theme—using **Mica Alt** in Dark Mode and **Acrylic** in Light Mode—with embedded album art and track metadata (`mutagen`).
* **Real-Time 60 FPS Visualizers:**
  * **Spectrum Bars** — Log-spaced frequency bars with falling peak caps
  * **Waveform** — Real-time oscilloscope view
  * **Radial Pulse** — Mirrored circular frequency ring
  * **Mirror Bars** — Symmetrical dual-sided spectrum bars
  * **Solar Mesh** — Audio-reactive 3D quad-sphere particle mesh
  * **Spectrum Wave** — Multi-band neon ribbon waves
  * *(Plus an extensible plugin architecture to drop in your own)*
* **Native OS Media Controls:** Full integration with Windows 11 System Media Transport Controls (Quick Settings, Lock Screen card, and keyboard/headphone media keys) and macOS Now Playing.
* **Keyboard Shortcuts:** `Space` (Play/Pause), `←` / `→` (Seek ±5s), `↑` / `↓` (Volume).

---

## Download & Run (Windows)

1. Go to the [Releases](https://github.com/Aryan-Purohit/spectrum-player/releases) page and download the latest `Spectrum.exe`.
2. Double-click `Spectrum.exe` to launch.

> **Note on Windows SmartScreen / Smart App Control:** Current builds are unsigned while open-source code signing is being set up. If Windows SmartScreen appears, click **More info → Run anyway**. If Windows 11 Smart App Control blocks the executable, you can run Spectrum directly from source below.

---

## Run from Source

### Prerequisites
* Python 3.11+

### Setup
```bash
git clone https://github.com/Aryan-Purohit/spectrum-player.git
cd spectrum-player
python -m venv .venv
```

Activate the virtual environment:
* **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
* **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and run:
```bash
pip install -r requirements.txt
python spectrum-player.py
```

---

## Building the Windows Executable

Spectrum is packaged with PyInstaller:

```powershell
pyinstaller --clean --onefile --windowed --icon "icon.ico" --add-data "icon.ico;." --add-data "visualizers;visualizers" --collect-all winrt --name "Spectrum" spectrum-player.py
```

The compiled executable will be output to `dist/Spectrum.exe`.

---

## Creating Custom Visualizers

Spectrum automatically discovers any visualizer module placed inside the `visualizers/` directory—no edits to `spectrum-player.py` required.

1. Create a new file in `visualizers/` (e.g., `visualizers/my_visualizer.py`).
2. Subclass `BaseVisualizer`, decorate it with `@register_visualizer`, and implement `render()`:

```python
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QColor, QBrush

from .base import AudioFrame, BaseVisualizer
from .registry import register_visualizer


@register_visualizer
class MyVisualizer(BaseVisualizer):
    name = "My Visualizer"

    def render(self, painter: QPainter, w: int, h: int, frame: AudioFrame) -> None:
        color = QColor("#60cdff") if frame.dark_mode else QColor("#0067c0")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))

        radius = 20.0 + frame.bass * (min(w, h) * 0.3)
        painter.drawEllipse(QRectF(w / 2 - radius, h / 2 - radius, radius * 2, radius * 2))
```

3. Restart `spectrum-player.py` and select your visualizer from the dropdown.

---

## Project Structure

```text
spectrum-player/
├── spectrum-player.py    # Main application, audio engine, and Fluent UI
├── media_controls.py     # Windows SMTC & macOS Now Playing integration
├── visualizers/          # Modular visualizer plugin library
│   ├── __init__.py       # Auto-discovery entry point
│   ├── base.py           # AudioFrame dataclass & BaseVisualizer ABC
│   ├── registry.py       # @register_visualizer decorator & lookup
│   ├── builtins.py       # Spectrum Bars, Waveform, Radial Pulse
│   └── ...               # Additional visualizer modules
├── icon.ico              # Application icon
├── requirements.txt      # Python dependencies
└── LICENSE               # Open-source license
```

---

## Code Signing Policy

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org). *(Pending approval)*

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
