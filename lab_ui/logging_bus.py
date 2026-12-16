from __future__ import annotations

import logging
import queue
import time
from typing import Optional

import tkinter as tk


class QueueHandler(logging.Handler):
    """Logging handler that pushes formatted records into a queue."""

    def __init__(self, q: queue.Queue):
        super().__init__()
        self.q = q

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.q.put_nowait(self.format(record))
        except Exception:
            self.handleError(record)


def install_text_logger(text_widget: tk.Text, name: str = "lab_ui",
                        level: int = logging.INFO) -> logging.Logger:
    """Attach a logger to a Text widget via a thread-safe queue.

    Returns the configured logger. The Text widget is polled with `after()`
    so worker threads can log safely.
    """
    q: queue.Queue[str] = queue.Queue()
    handler = QueueHandler(q)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s",
                                           datefmt="%H:%M:%S"))

    logger = logging.getLogger(name)
    logger.setLevel(level)
    # Avoid duplicate handlers when re-creating panels during development.
    if not any(isinstance(h, QueueHandler) for h in logger.handlers):
        logger.addHandler(handler)
    # Also keep a reference so tests/tools can inspect it if needed.
    logger._lab_ui_queue = q  # type: ignore[attr-defined]

    def poll() -> None:
        try:
            while True:
                msg = q.get_nowait()
                _append(text_widget, msg)
        except queue.Empty:
            pass
        # Keep polling as long as the widget exists.
        if text_widget.winfo_exists():
            text_widget.after(120, poll)

    poll()
    return logger


def _append(text_widget: tk.Text, msg: str) -> None:
    text_widget.configure(state="normal")
    text_widget.insert("end", msg + "\n")
    text_widget.see("end")
    text_widget.configure(state="disabled")


def log_banner(logger: logging.Logger) -> None:
    logger.info("Consola lista. Modo laboratorio (sin acciones sobre dispositivo).")
