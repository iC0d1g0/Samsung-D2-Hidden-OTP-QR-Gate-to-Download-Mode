from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path


def is_windows() -> bool:
    return platform.system().lower().startswith("win")


def validate_tool_path(path: str) -> tuple[bool, str]:
    p = Path(path).expanduser()
    if not path.strip():
        return False, "No se seleccionó ninguna ruta."
    if not p.exists():
        return False, f"La ruta no existe: {p}"
    if not p.is_file():
        return False, f"La ruta no es un archivo: {p}"
    # On Windows .exe is common; on others allow any executable bit.
    if not is_windows() and not os.access(p, os.X_OK):
        return True, f"Advertencia: el archivo no tiene bit ejecutable ({p}). Se intentará lanzar igual."
    return True, f"Ruta válida: {p}"


def launch_tool(path: str) -> subprocess.Popen:
    p = Path(path).expanduser()
    # Launch without shell, no extra args. User is responsible for tool usage.
    if is_windows():
        return subprocess.Popen([str(p)], cwd=str(p.parent))
    return subprocess.Popen([str(p)], cwd=str(p.parent))
