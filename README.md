# Spectrum

A lightweight, native desktop music player and real-time 60 FPS audio visualizer built with Python and PyQt6, featuring native Windows 11 **Mica Alt** (Dark Mode) and **Acrylic** (Light Mode) styling.

<!-- Replace with a screenshot or GIF of Spectrum in action -->
<!-- ![Spectrum Preview](./docs/preview.gif) -->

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
git clone [https://github.com/Aryan-Purohit/spectrum-player.git](https://github.com/Aryan-Purohit/spectrum-player.git)
cd spectrum-player
python -m venv .venv