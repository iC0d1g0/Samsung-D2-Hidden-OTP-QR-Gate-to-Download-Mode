from __future__ import annotations

import logging
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from lab_ui.assets import existing_steps


class AssistantPanel(ttk.Frame):
    """Step-by-step assistant that shows evidence images to reveal QR mode."""

    def __init__(self, master: tk.Misc, logger: logging.Logger):
        super().__init__(master, padding=8)
        self.logger = logger
        self.steps = existing_steps()
        self.index = 0
        self._photo: ImageTk.PhotoImage | None = None
        self._image_path: Path | None = None

        self._build()
        self._render()

    def _build(self) -> None:
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(1, weight=1)

        header = ttk.Label(self, text="Asistente: revelar el modo QR (D2 -> OTP)",
                           font=("TkDefaultFont", 12, "bold"))
        header.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        # Image area
        img_frame = ttk.LabelFrame(self, text="Evidencia (imagen del proyecto)")
        img_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        img_frame.rowconfigure(0, weight=1)
        img_frame.columnconfigure(0, weight=1)

        self.image_label = ttk.Label(img_frame, anchor="center")
        self.image_label.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.image_caption = ttk.Label(img_frame, text="", foreground="#444444")
        self.image_caption.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))

        # Text / controls area
        side = ttk.Frame(self)
        side.grid(row=1, column=1, sticky="nsew")
        side.rowconfigure(1, weight=1)
        side.columnconfigure(0, weight=1)

        self.step_title = ttk.Label(side, text="", font=("TkDefaultFont", 11, "bold"),
                                    wraplength=360, justify="left")
        self.step_title.grid(row=0, column=0, sticky="w", pady=(0, 6))

        text_frame = ttk.LabelFrame(side, text="Instrucciones")
        text_frame.grid(row=1, column=0, sticky="nsew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)
        self.body = tk.Text(text_frame, wrap="word", height=14, width=42, padx=8, pady=8)
        self.body.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(text_frame, orient="vertical", command=self.body.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.body.configure(yscrollcommand=scroll.set, state="disabled")

        nav = ttk.Frame(side)
        nav.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        nav.columnconfigure(1, weight=1)
        self.prev_btn = ttk.Button(nav, text="◀ Anterior", command=self.prev_step)
        self.prev_btn.grid(row=0, column=0, sticky="w")
        self.pos_label = ttk.Label(nav, text="")
        self.pos_label.grid(row=0, column=1)
        self.next_btn = ttk.Button(nav, text="Siguiente ▶", command=self.next_step)
        self.next_btn.grid(row=0, column=2, sticky="e")

        self.confirm_var = tk.BooleanVar(value=False)
        self.confirm = ttk.Checkbutton(
            side,
            text="Confirmo que la pantalla QR/OTP está visible (solo guía, no envía nada)",
            variable=self.confirm_var,
            command=self._on_confirm,
        )
        self.confirm.grid(row=3, column=0, sticky="w", pady=(10, 0))

        self.note = ttk.Label(
            side,
            text=(
                "Nota: abrir la pantalla NO autoriza Download Mode. El OTP de 8 dígitos\n"
                "solo lo puede generar el servicio autorizado / llave privada correspondiente."
            ),
            foreground="#7a3d00",
            justify="left",
        )
        self.note.grid(row=4, column=0, sticky="w", pady=(10, 0))

    def _render(self) -> None:
        if not self.steps:
            self.step_title.configure(text="No se encontraron imágenes de evidencia")
            self._set_body("No hay imágenes en images/. Verifica el repositorio.")
            self.image_label.configure(text="(sin imagen)", image="")
            self.pos_label.configure(text="0/0")
            return
        step = self.steps[self.index]
        self.step_title.configure(text=step["title"])
        self._set_body(step["text"])
        self.pos_label.configure(text=f"{self.index + 1}/{len(self.steps)}")
        self.prev_btn.state(["!disabled"] if self.index > 0 else ["disabled"])
        self.next_btn.state(["!disabled"] if self.index < len(self.steps) - 1 else ["disabled"])
        self._load_image(Path(step["image"]))

    def _set_body(self, text: str) -> None:
        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        self.body.insert("1.0", text)
        self.body.configure(state="disabled")

    def _load_image(self, path: Path) -> None:
        self._image_path = path
        if not path.is_file():
            self.image_label.configure(text=f"(imagen no encontrada: {path.name})", image="")
            self.image_caption.configure(text=str(path))
            self._photo = None
            return
        try:
            img = Image.open(path)
            # Fit into a reasonable box while keeping aspect ratio.
            max_w, max_h = 720, 520
            img.thumbnail((max_w, max_h), Image.LANCZOS)
            self._photo = ImageTk.PhotoImage(img)
            self.image_label.configure(image=self._photo, text="")
            self.image_caption.configure(text=f"{path.name}  ({img.width}x{img.height} mostrado)")
        except Exception as exc:
            self.image_label.configure(text=f"(no se pudo cargar: {path.name})", image="")
            self.image_caption.configure(text=str(exc))
            self._photo = None

    def prev_step(self) -> None:
        if self.index > 0:
            self.index -= 1
            self._render()
            self.logger.info("Asistente: paso %s/%s", self.index + 1, len(self.steps))

    def next_step(self) -> None:
        if self.index < len(self.steps) - 1:
            self.index += 1
            self._render()
            self.logger.info("Asistente: paso %s/%s", self.index + 1, len(self.steps))

    def _on_confirm(self) -> None:
        if self.confirm_var.get():
            self.logger.info("Asistente: usuario confirmó que la pantalla QR/OTP está visible.")
        else:
            self.logger.info("Asistente: confirmación de pantalla QR desmarcada.")
