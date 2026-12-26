from .base import AudioFrame, BaseVisualizer
from .registry import (
    register_visualizer,
    get_visualizer_names,
    create_visualizer,
    discover_visualizers,
)
from . import builtins  # Ensures default visualizers are always bundled

discover_visualizers(__name__, __path__)

__all__ = [
    "AudioFrame",
    "BaseVisualizer",
    "register_visualizer",
    "get_visualizer_names",
    "create_visualizer",
]