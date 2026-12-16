from __future__ import annotations

import logging
import tkinter as tk
from tkinter import filedialog, ttk

from lab_ui.logging_bus import install_text_logger, log_banner
from lab_ui.state import AppState
from lab_ui.ui.assistant_panel import AssistantPanel
from lab_ui.ui.placeholders import PlaceholderPanel
from lab_ui.ui.qr_panel import QrPanel
from lab_ui.ui.key_panel import KeyPanel
from lab_ui.ui.odin_panel import OdinPanel


class MainWindow(ttk.Frame):
    def __init__(self, root: tk.Tk):
        super().__init__(root)
        self.root = root
        self.state = AppState()
        self.pack(fill="both", expand=True)

        self._build()
        self.logger = install_text_logger(self.console_text, name="lab_ui")
        log_banner(self.logger)
        self.logger.info("Fase 4 cargada: asistente + QR + clave/OTP + extracción Odin/firmware. Pestañas 5-6 son placeholders.")

    def _build(self) -> None:
        self.root.title("D2 QR/OTP — Herramienta de laboratorio (fase 4)")
        self.root.geometry("1280x820")
        self.root.minsize(980, 680)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=3)
        self.rowconfigure(1, weight=1)

        # Top: notebook
        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))

        # Bottom: console
        console_frame = ttk.LabelFrame(self, text="Consola / log del proceso")
        console_frame.grid(row=1, column=0, sticky="nsew", padx=8, pady=(4, 8))
        console_frame.columnconfigure(0, weight=1)
        console_frame.rowconfigure(0, weight=1)

        self.console_text = tk.Text(console_frame, height=10, wrap="word", state="disabled",
                                    background="#111111", foreground="#e6e6e6",
                                    insertbackground="#e6e6e6")
        self.console_text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(console_frame, orient="vertical", command=self.console_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.console_text.configure(yscrollcommand=scroll.set)

        btns = ttk.Frame(console_frame)
        btns.grid(row=0, column=2, sticky="ns", padx=(6, 4), pady=4)
        ttk.Button(btns, text="Limpiar", command=self._clear_console).pack(fill="x", pady=(0, 4))
        ttk.Button(btns, text="Copiar", command=self._copy_console).pack(fill="x", pady=(0, 4))
        ttk.Button(btns, text="Guardar", command=self._save_console).pack(fill="x")

        # Tabs (phase 3 implements assistant + QR reader + key/OTP)
        self.assistant = AssistantPanel(self.notebook, logger=logging.getLogger("lab_ui"))
        self.notebook.add(self.assistant, text="1. Asistente (QR)")

        self.qr_panel = QrPanel(self.notebook, logger=logging.getLogger("lab_ui"), state=self.state)
        self.notebook.add(self.qr_panel, text="2. Lector QR")

        self.key_panel = KeyPanel(self.notebook, logger=logging.getLogger("lab_ui"), state=self.state,
                                  on_qr_loaded=self._on_demo_qr_loaded)
        self.notebook.add(self.key_panel, text="3. Clave privada / OTP")

        self.odin_panel = OdinPanel(self.notebook, logger=logging.getLogger("lab_ui"), state=self.state)
        self.notebook.add(self.odin_panel, text="4. Odin / Firmware")

        self.notebook.add(PlaceholderPanel(
            self.notebook,
            "5. RSA laboratorio (derivar / simulación)",
            "Derivación paso a paso con llave válida y simulación educativa de fuerza bruta "
            "(RSA-4096 inviable) con contador/log y tope. No rompe retos reales."
        ), text="5. RSA lab")

        self.notebook.add(PlaceholderPanel(
            self.notebook,
            "6. Validar con server (por implementar)",
            "Stub/mock: mostrará el payload (hash/fingerprint, sin secretos) y registrará que la "
            "validación remota está pendiente de implementación."
        ), text="6. Server")

    def _clear_console(self) -> None:
        self.console_text.configure(state="normal")
        self.console_text.delete("1.0", "end")
        self.console_text.configure(state="disabled")

    def _copy_console(self) -> None:
        content = self.console_text.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        logging.getLogger("lab_ui").info("Consola copiada al portapapeles (%s chars).", len(content))

    def _save_console(self) -> None:
        content = self.console_text.get("1.0", "end-1c")
        path = filedialog.asksaveasfilename(
            title="Guardar log de consola",
            defaultextension=".log",
            filetypes=[("Log", "*.log"), ("Texto", "*.txt"), ("Todos", "*.*")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        logging.getLogger("lab_ui").info("Consola guardada en: %s", path)

    def _on_demo_qr_loaded(self, text: str, source: str, info: dict) -> None:
        # Demo generated a synthetic QR: reflect it in the QR panel for visibility.
        try:
            self.qr_panel._set_qr_text(text)
            self.qr_panel.inspect_current(source=source)
        except Exception as exc:
            logging.getLogger("lab_ui").warning("No se pudo reflejar QR demo en panel QR: %s", exc)
