from __future__ import annotations

import logging
import queue
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from PIL import Image, ImageTk

from lab_ui.core.camera import CameraReader, camera_available, decode_qr_from_image_file
from lab_ui.core.qr_inspect import inspect_qr_text, normalize_qr_text
from lab_ui.state import AppState


class QrPanel(ttk.Frame):
    """Step 2: capture/load a QR envelope and inspect it."""

    def __init__(self, master: tk.Misc, logger: logging.Logger, state: AppState):
        super().__init__(master, padding=8)
        self.logger = logger
        self.state = state
        self.reader: Optional[CameraReader] = None
        self._photo: ImageTk.PhotoImage | None = None
        self._ui_queue: queue.Queue = queue.Queue()
        self._build()
        self._poll_ui_queue()

    def _build(self) -> None:
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(1, weight=1)

        header = ttk.Label(self, text="Lector de QR: cámara / archivo / texto",
                           font=("TkDefaultFont", 12, "bold"))
        header.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        # Left: camera / image preview
        left = ttk.LabelFrame(self, text="Cámara / imagen")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        self.preview = ttk.Label(left, text="(sin vista previa)", anchor="center")
        self.preview.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        cam_controls = ttk.Frame(left)
        cam_controls.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))
        cam_controls.columnconfigure(6, weight=1)
        ttk.Label(cam_controls, text="Índice cámara:").grid(row=0, column=0, sticky="w")
        self.cam_index = tk.StringVar(value="0")
        ttk.Spinbox(cam_controls, from_=0, to=10, width=4, textvariable=self.cam_index).grid(row=0, column=1, padx=(4, 8))
        self.btn_start = ttk.Button(cam_controls, text="Abrir cámara", command=self.start_camera)
        self.btn_start.grid(row=0, column=2, padx=(0, 4))
        self.btn_stop = ttk.Button(cam_controls, text="Detener", command=self.stop_camera, state="disabled")
        self.btn_stop.grid(row=0, column=3, padx=(0, 8))
        ttk.Button(cam_controls, text="Cargar imagen QR...", command=self.load_qr_image).grid(row=0, column=4)
        self.cam_status = ttk.Label(cam_controls, text="", foreground="#444444")
        self.cam_status.grid(row=0, column=5, columnspan=2, sticky="w", padx=(8, 0))

        # Right: text / actions / result
        right = ttk.Frame(self)
        right.grid(row=1, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        right.rowconfigure(4, weight=1)

        ttk.Label(right, text="Contenido QR (texto Base64 del envelope):").grid(row=0, column=0, sticky="w")
        self.qr_text = tk.Text(right, height=8, wrap="char")
        self.qr_text.grid(row=1, column=0, sticky="nsew")
        qscroll = ttk.Scrollbar(right, orient="vertical", command=self.qr_text.yview)
        qscroll.grid(row=1, column=1, sticky="ns")
        self.qr_text.configure(yscrollcommand=qscroll.set)

        actions = ttk.Frame(right)
        actions.grid(row=2, column=0, sticky="ew", pady=6)
        ttk.Button(actions, text="Cargar archivo texto...", command=self.load_text_file).pack(side="left")
        ttk.Button(actions, text="Usar ejemplo del repo", command=self.load_example).pack(side="left", padx=4)
        ttk.Button(actions, text="Validar / Inspeccionar", command=self.inspect_current).pack(side="left", padx=4)
        ttk.Button(actions, text="Limpiar", command=self.clear).pack(side="left")

        ttk.Label(right, text="Resultado de inspección (sin descifrar):").grid(row=3, column=0, sticky="w")
        self.result = tk.Text(right, height=12, wrap="word")
        self.result.grid(row=4, column=0, sticky="nsew")
        rscroll = ttk.Scrollbar(right, orient="vertical", command=self.result.yview)
        rscroll.grid(row=4, column=1, sticky="ns")
        self.result.configure(yscrollcommand=rscroll.set)
        self._set_result("Carga un QR (cámara/imagen/archivo) o pega el texto y pulsa 'Validar / Inspeccionar'.")

        note = ttk.Label(
            right,
            text=(
                "Nota: la inspección valida formato/estructura (D201, 541B, 724 chars). "
                "NO descifra el cuerpo ni revela el OTP. Para obtener el OTP de un QR real "
                "se requiere la llave privada correspondiente o un flujo autorizado."
            ),
            foreground="#7a3d00", wraplength=420, justify="left",
        )
        note.grid(row=5, column=0, sticky="w", pady=(8, 0))

    # --- camera ---
    def start_camera(self) -> None:
        ok, reason = camera_available()
        if not ok:
            messagebox.showwarning("Cámara no disponible", reason)
            self.logger.warning("Cámara: %s", reason)
            return
        if self.reader and self.reader.is_running():
            return
        try:
            index = int(self.cam_index.get())
        except ValueError:
            messagebox.showerror("Índice inválido", "El índice de cámara debe ser un número (0, 1, ...).")
            return
        self.logger.info("Abriendo cámara índice %s...", index)
        self.reader = CameraReader(
            index=index,
            on_frame=lambda f: self._ui_queue.put(("frame", f)),
            on_qr=lambda t: self._ui_queue.put(("qr", t)),
            on_error=lambda e: self._ui_queue.put(("error", e)),
            on_status=lambda s: self._ui_queue.put(("status", s)),
        )
        self.reader.start()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")

    def stop_camera(self) -> None:
        if self.reader:
            self.reader.stop()
            self.logger.info("Cámara: solicitando detención...")
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")

    def _poll_ui_queue(self) -> None:
        try:
            while True:
                kind, payload = self._ui_queue.get_nowait()
                if kind == "frame":
                    self._show_frame(payload)
                elif kind == "qr":
                    self._on_qr_captured(payload, source="cámara")
                    self.stop_camera()
                elif kind == "error":
                    self.logger.error("Cámara: %s", payload)
                    self.cam_status.configure(text=str(payload))
                    messagebox.showerror("Cámara", str(payload))
                    self.stop_camera()
                elif kind == "status":
                    self.cam_status.configure(text=str(payload))
                    self.logger.info("Cámara: %s", payload)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(40, self._poll_ui_queue)

    def _show_frame(self, frame) -> None:
        # frame: CameraFrame(rgb_bytes, width, height)
        try:
            img = Image.frombytes("RGB", (frame.width, frame.height), frame.rgb_bytes)
            # fit preview
            max_w, max_h = 760, 520
            img.thumbnail((max_w, max_h), Image.LANCZOS)
            self._photo = ImageTk.PhotoImage(img)
            self.preview.configure(image=self._photo, text="")
        except Exception:
            pass

    # --- load inputs ---
    def load_qr_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleccionar imagen con QR",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.bmp *.webp"), ("Todos", "*.*")],
        )
        if not path:
            return
        try:
            text = decode_qr_from_image_file(path)
        except Exception as exc:
            self.logger.error("Imagen QR: %s", exc)
            messagebox.showerror("No se pudo leer el QR", str(exc))
            return
        self.logger.info("QR decodificado desde imagen: %s", path)
        self._set_qr_text(text)
        self._on_qr_captured(text, source=f"imagen:{path}")

    def load_text_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleccionar archivo de texto QR",
            filetypes=[("Texto", "*.txt *.b64 *.qr"), ("Todos", "*.*")],
        )
        if not path:
            return
        try:
            text = open(path, "r", encoding="utf-8").read()
        except Exception as exc:
            self.logger.error("Archivo QR: %s", exc)
            messagebox.showerror("No se pudo leer el archivo", str(exc))
            return
        self._set_qr_text(text)
        self.logger.info("Texto QR cargado desde archivo: %s", path)
        self.inspect_current(source=f"archivo:{path}")

    def load_example(self) -> None:
        from lab_ui.assets import EXAMPLES_DIR
        path = EXAMPLES_DIR / "qr-envelope.txt"
        if not path.is_file():
            messagebox.showerror("Ejemplo no encontrado", f"No existe: {path}")
            return
        text = path.read_text(encoding="utf-8")
        self._set_qr_text(text)
        self.logger.info("Ejemplo cargado: %s", path)
        self.inspect_current(source="ejemplo-repo")

    def inspect_current(self, source: str = "texto/manual") -> None:
        raw = self.qr_text.get("1.0", "end-1c")
        text = normalize_qr_text(raw)
        if not text:
            messagebox.showwarning("Sin contenido", "Pega o carga un texto QR primero.")
            return
        try:
            info = inspect_qr_text(text)
        except Exception as exc:
            self.state.clear_qr()
            self.logger.error("Inspección QR falló: %s", exc)
            self._set_result(f"INVALIDO: {exc}")
            messagebox.showerror("QR inválido", str(exc))
            return
        self.state.set_qr(text, source, info)
        self.logger.info("QR válido (%s): %s chars, envelope %sB, header=%s",
                         source, info.get("base64_characters"), info.get("envelope_bytes"),
                         info.get("public_header_text"))
        lines = [
            "VALIDO (estructura del envelope)",
            f"Fuente: {source}",
            f"Base64: {info.get('base64_characters')} chars",
            f"Envelope: {info.get('envelope_bytes')} bytes",
            f"Header público ({info.get('public_header_bytes')} bytes): {info.get('public_header_text')}",
            f"Header hex: {info.get('public_header_hex')}",
            f"Body protegido: {info.get('protected_body_bytes')} bytes (cifrado, no descifrado)",
            f"SHA256 body protegido: {info.get('protected_body_sha256')}",
            f"SHA256 envelope: {info.get('envelope_sha256')}",
            f"Layout coincide ZZI8: {info.get('layout_matches_zzi8_envelope')}",
            f"Validez criptográfica: {info.get('cryptographic_validity')}",
            "",
            "Siguiente paso: cargar la llave privada correspondiente (fase 3) para descifrar y derivar OTP.",
            "IMPORTANTE: la llave pública del repo NO descifra retos reales.",
        ]
        self._set_result("\n".join(lines))

    def _on_qr_captured(self, text: str, source: str) -> None:
        self._set_qr_text(text)
        self.inspect_current(source=source)

    def clear(self) -> None:
        self.stop_camera()
        self._set_qr_text("")
        self.state.clear_qr()
        self.preview.configure(image="", text="(sin vista previa)")
        self._photo = None
        self._set_result("Limpio. Carga un QR para continuar.")
        self.logger.info("Panel QR: limpiado.")

    # --- helpers ---
    def _set_qr_text(self, text: str) -> None:
        self.qr_text.delete("1.0", "end")
        self.qr_text.insert("1.0", text.strip())

    def _set_result(self, text: str) -> None:
        self.result.configure(state="normal")
        self.result.delete("1.0", "end")
        self.result.insert("1.0", text)
        self.result.configure(state="disabled")
