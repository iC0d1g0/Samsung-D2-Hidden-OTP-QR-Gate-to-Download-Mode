from __future__ import annotations

import logging
import webbrowser
import tkinter as tk
from tkinter import ttk

from lab_ui.state import AppState


LINKS = {
    "nullctrix": "https://github.com/NullCicatrix",
    "icodigo": "https://github.com/iC0d1g0",
}


class ServerPanel(ttk.Frame):
    """Step 6: server validation stub + project/dev links."""

    def __init__(self, master: tk.Misc, logger: logging.Logger, state: AppState):
        super().__init__(master, padding=16)
        self.logger = logger
        self.state = state
        self._build()

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)

        ttk.Label(
            self,
            text="6. Validar con server (por implementar)",
            font=("TkDefaultFont", 13, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 12))

        box = ttk.LabelFrame(self, text="Estado")
        box.grid(row=1, column=0, sticky="ew")
        box.columnconfigure(0, weight=1)

        # Message area with clickable links
        msg = tk.Text(box, wrap="word", height=8, padx=12, pady=12, relief="flat")
        msg.grid(row=0, column=0, sticky="ew", padx=8, pady=8)

        msg.insert("1.0", "Esta función está en desarrollo por ")
        self._insert_link(msg, "NullCTrix", LINKS["nullctrix"])
        msg.insert("end", " y ")
        self._insert_link(msg, "iCodigo Desbloqueos", LINKS["icodigo"])
        msg.insert(
            "end",
            ".\n\n"
            "Síguenos si eres fanático de la ingeniería inversa de software y el desbloqueo:\n\n"
            "GitHub: ",
        )
        self._insert_link(msg, "https://github.com/NullCicatrix", LINKS["nullctrix"])
        msg.insert("end", "  (")
        self._insert_link(msg, "NullCTrix", LINKS["nullctrix"])
        msg.insert("end", ")\nGitHub: ")
        self._insert_link(msg, "https://github.com/iC0d1g0", LINKS["icodigo"])
        msg.insert("end", "  (")
        self._insert_link(msg, "iCodigo Desbloqueo", LINKS["icodigo"])
        msg.insert("end", ")\n")

        # Blend with ttk background where possible.
        try:
            bg = ttk.Style(self).lookup("TFrame", "background") or self.winfo_toplevel().cget("bg")
        except Exception:
            bg = "#f0f0f0"
        msg.configure(state="disabled", background=bg, cursor="arrow")

        note = ttk.Label(
            self,
            text=(
                "Nota: la validación remota/servidor aún no está implementada. "
                "Cuando esté disponible, este panel permitirá validar el resultado contra el servicio autorizado "
                "(sin exponer secretos en el log)."
            ),
            foreground="#444444",
            wraplength=900,
            justify="left",
        )
        note.grid(row=2, column=0, sticky="w", pady=(12, 0))

    def _insert_link(self, widget: tk.Text, text: str, url: str) -> None:
        tag = f"link_{id(self)}_{widget.index('end')}"
        widget.insert("end", text, (tag,))
        widget.tag_configure(tag, foreground="#0b57d0", underline=True)
        widget.tag_bind(tag, "<Button-1>", lambda _e, u=url: self._open(url))
        widget.tag_bind(tag, "<Enter>", lambda _e: widget.configure(cursor="hand2"))
        widget.tag_bind(tag, "<Leave>", lambda _e: widget.configure(cursor=""))

    def _open(self, url: str) -> None:
        self.logger.info("Abriendo enlace: %s", url)
        webbrowser.open(url)
