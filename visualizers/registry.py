import importlib
import importlib.util
import os
import pkgutil
import sys
from typing import Type
from .base import BaseVisualizer

_REGISTRY: dict[str, Type[BaseVisualizer]] = {}


def register_visualizer(cls: Type[BaseVisualizer]) -> Type[BaseVisualizer]:
    """Class decorator to register a visualizer into the library."""
    if not issubclass(cls, BaseVisualizer):
        raise TypeError(f"{cls.__name__} must inherit from BaseVisualizer")
    _REGISTRY[cls.name] = cls
    return cls


def get_visualizer_names() -> list[str]:
    return list(_REGISTRY.keys())


def create_visualizer(name: str) -> BaseVisualizer:
    cls = _REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"Unknown visualizer: {name!r}")
    return cls()


def _load_py_files_from_dir(package_name: str, directory: str, skip: set[str]) -> None:
    if not os.path.isdir(directory):
        return
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".py") or fname.startswith("_"):
            continue
        mod_name = fname[:-3]
        if mod_name in skip:
            continue
        full_name = f"{package_name}.{mod_name}"
        if full_name in sys.modules:
            continue
        file_path = os.path.join(directory, fname)
        spec = importlib.util.spec_from_file_location(full_name, file_path)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            sys.modules[full_name] = mod
            spec.loader.exec_module(mod)


def discover_visualizers(package_name: str, package_path: list[str]) -> None:
    """Auto-imports all visualizer .py files in both normal Python and PyInstaller builds."""
    skip = {"base", "registry"}

    if getattr(sys, "frozen", False):
        # 1. Load visualizers bundled via --add-data
        bundled_dir = os.path.join(sys._MEIPASS, package_name)
        _load_py_files_from_dir(package_name, bundled_dir, skip)

        # 2. Also load any external visualizers placed in a folder next to Spectrum.exe
        external_dir = os.path.join(os.path.dirname(sys.executable), package_name)
        _load_py_files_from_dir(package_name, external_dir, skip)
        return

    # Standard Python execution
    for _, mod_name, _ in pkgutil.iter_modules(package_path):
        if mod_name not in skip and not mod_name.startswith("_"):
            importlib.import_module(f"{package_name}.{mod_name}")