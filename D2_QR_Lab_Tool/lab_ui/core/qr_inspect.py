from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

# Reuse the canonical inspector from tools/inspect_qr.py to avoid protocol drift.
_REPO_ROOT = Path(__file__).resolve().parents[2]
_TOOL = _REPO_ROOT / "tools" / "inspect_qr.py"


def _load_tool():
    spec = spec_from_file_location("_lab_inspect_qr", _TOOL)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo cargar el inspector: {_TOOL}")
    mod = module_from_spec(spec)
    import sys as _sys
    _sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = None


def inspect_qr_text(text: str) -> dict[str, Any]:
    """Validate and inspect a textual D2 QR envelope.

    Returns the dict produced by tools.inspect_qr.inspect().
    Raises ValueError on invalid input.
    """
    global _mod
    if _mod is None:
        _mod = _load_tool()
    return _mod.inspect(text)


def normalize_qr_text(text: str) -> str:
    """Normalize QR payload text (strip whitespace/BOM-like spaces)."""
    return "".join(text.split())
