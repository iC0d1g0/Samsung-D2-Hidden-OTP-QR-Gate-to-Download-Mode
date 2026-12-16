from __future__ import annotations

import logging
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Optional

from cryptography.hazmat.primitives.asymmetric import rsa

from lab_ui.core import demo as demo_core
from lab_ui.core.keyring import load_private_key, private_key_info
from lab_ui.core.qr_decode import decode_qr_text, summarize_result
from lab_ui.state import AppState


class KeyPanel(ttk.Frame):
    """Step 3: load private key and decrypt/derive OTP from loaded QR."""

    def __init__(self, master: tk.Misc, logger: logging.Logger, state: AppState,
                 on_qr_loaded=None):
        super().__init__(master, padding=8)
        self.logger = logger
        self.state = state
        self.on_qr_loaded = on_qr_loaded  # callback(text, source, info_dict) to refresh QR panel
        self._private_key: Optional[rsa.RSAPrivateKey] = None
        self._key_info: dict = {}
        self._last_result: dict = {}
        self._build()

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(3, weight=1)

        header = ttk.Label(self, text="Clave privada + validación contra QR",
                           font=("TkDefaultFont", 12, "bold"))
        header.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        # Key box
        key_box = ttk.LabelFrame(self, text="Llave privada (laboratorio / autorizada)")
        key_box.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
        key_box.columnconfigure(1, weight=1)

        ttk.Button(key_box, text="Cargar llave privada...", command=self.load_key).grid(
            row=0, column=0, padx=6, pady=6, sticky="w")
        ttk.Button(key_box, text="Descargar/limpiar llave", command=self.clear_key).grid(
            row=0, column=1, padx=6, pady=6, sticky="w")

        self.key_status = ttk.Label(key_box, text="Sin llave cargada.", foreground="#444444")
        self.key_status.grid(row=1, column=0, columnspan=2, sticky="w", padx=6)

        self.key_meta = tk.Text(key_box, height=7, wrap="word")
        self.key_meta.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)
        self._set_text(self.key_meta, "Carga una llave privada PEM/DER.\n"
                       "La llave nunca se muestra; solo se muestra su huella (SHA256 SPKI pública derivada).")

        # Actions box
        actions = ttk.LabelFrame(self, text="Acciones")
        actions.grid(row=1, column=1, sticky="nsew", pady=(0, 8))
        for i in range(2):
            actions.columnconfigure(i, weight=1)

        ttk.Button(actions, text="Descifrar / derivar OTP (QR cargado)", command=self.decrypt_current).grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=(6, 4))
        ttk.Button(actions, text="Demo laboratorio: generar llave + QR + OTP", command=self.run_demo).grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=6, pady=4)

        self.show_sensitive = tk.BooleanVar(value=False)
        ttk.Checkbutton(actions, text="Mostrar campos sensibles en resultado (DID/UN/SN/IMEI/nonce)",
                        variable=self.show_sensitive).grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=4)

        self.qr_status = ttk.Label(actions, text="QR cargado: (ninguno)", foreground="#444444")
        self.qr_status.grid(row=3, column=0, columnspan=2, sticky="w", padx=6, pady=(4, 2))

        ttk.Button(actions, text="Refrescar estado QR", command=self.refresh_qr_status).grid(
            row=4, column=0, sticky="w", padx=6, pady=(2, 6))

        note = ttk.Label(
            actions,
            text=(
                "Límite real: un QR real de dispositivo solo se descifra con la llave privada\n"
                "correspondiente o flujo autorizado. La llave pública del repo NO descifra retos reales.\n"
                "La demo usa una llave/QR sintéticos de laboratorio (no dispositivo real)."
            ),
            foreground="#7a3d00", justify="left",
        )
        note.grid(row=5, column=0, columnspan=2, sticky="w", padx=6, pady=(4, 6))

        # Result
        result_box = ttk.LabelFrame(self, text="Resultado / OTP")
        result_box.grid(row=3, column=0, columnspan=2, sticky="nsew")
        result_box.columnconfigure(0, weight=1)
        result_box.rowconfigure(0, weight=1)
        self.result = tk.Text(result_box, wrap="word")
        self.result.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        scroll = ttk.Scrollbar(result_box, orient="vertical", command=self.result.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=6)
        self.result.configure(yscrollcommand=scroll.set)
        self._set_result("Carga un QR (pestaña 2) y una llave privada, luego pulsa 'Descifrar / derivar OTP'.\n"
                         "O usa 'Demo laboratorio' para generar un round-trip sintético completo.")

    # --- key loading ---
    def load_key(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleccionar llave privada (PEM/DER)",
            filetypes=[("Llaves PEM/DER", "*.pem *.key *.der *.bin"), ("Todos", "*.*")],
        )
        if not path:
            return
        password: bytes | None = None
        # Try without password first; if it fails, ask.
        try:
            key = load_private_key(path, password=None)
        except Exception:
            pw = simpledialog.askstring("Contraseña de llave", "Contraseña (dejar vacío si no aplica):",
                                        show="*", parent=self)
            if pw is None:
                return
            password = pw.encode("utf-8") if pw else None
            try:
                key = load_private_key(path, password=password)
            except Exception as exc:
                self.logger.error("Llave privada: no se pudo cargar: %s", exc)
                messagebox.showerror("Error al cargar llave", str(exc))
                return
        self._private_key = key
        self._key_info = private_key_info(key, path)
        self.state.private_key_path = path
        self.state.private_key_obj = key
        bits = self._key_info.get("bits")
        fp = self._key_info.get("public_spki_sha256")
        matches_fw = self._key_info.get("matches_documented_zzi8_firmware_public")
        self.key_status.configure(text=f"Llave cargada: {path}")
        lines = [
            f"Archivo: {path}",
            f"Tipo: {self._key_info.get('type')}",
            f"Bits: {bits}",
            f"Exponente público: {self._key_info.get('exponent')}",
            f"SHA256 SPKI pública (derivada): {fp}",
            f"Coincide con llave pública firmware ZZI8 documentada: {matches_fw}",
            "",
            "IMPORTANTE: la llave privada no se muestra ni se copia al log.",
        ]
        if matches_fw:
            lines.append("AVISO: esta llave corresponde a la pública ZZI8 documentada (caso extraordinario).")
        else:
            lines.append("Nota: no coincide con la pública ZZI8 documentada (normal para llaves de laboratorio).")
        self._set_text(self.key_meta, "\n".join(lines))
        self.logger.info("Llave privada cargada (%s bits). SHA256 SPKI pub: %s", bits, fp)
        self.logger.info("Coincide con pública firmware ZZI8: %s", matches_fw)

    def clear_key(self) -> None:
        self._private_key = None
        self._key_info = {}
        self.state.private_key_path = ""
        self.state.private_key_obj = None
        self.key_status.configure(text="Sin llave cargada.")
        self._set_text(self.key_meta, "Llave limpiada de memoria.")
        self.logger.info("Llave privada limpiada de la sesión.")

    # --- decrypt ---
    def refresh_qr_status(self) -> None:
        if self.state.qr_text:
            src = self.state.qr_source or "desconocido"
            n = len(self.state.qr_text)
            self.qr_status.configure(text=f"QR cargado: sí ({n} chars, fuente: {src})")
        else:
            self.qr_status.configure(text="QR cargado: (ninguno)")

    def decrypt_current(self) -> None:
        self.refresh_qr_status()
        if not self.state.qr_text:
            messagebox.showwarning("Falta QR", "Primero carga/valida un QR en la pestaña '2. Lector QR'.")
            return
        if self._private_key is None:
            messagebox.showwarning("Falta llave", "Carga una llave privada primero.")
            return
        self._set_result("Descifrando... (ejecutando en segundo plano)")
        self.logger.info("Iniciando descifrado/derivación OTP (fuente QR: %s)...", self.state.qr_source)

        qr_text = self.state.qr_text
        key = self._private_key

        def work():
            try:
                result = decode_qr_text(qr_text, key)
                self.after(0, lambda: self._on_decrypt_ok(result))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_decrypt_err(e))

        threading.Thread(target=work, daemon=True, name="decrypt-worker").start()

    def _on_decrypt_ok(self, result: dict) -> None:
        self._last_result = result
        self.state.otp_result = str(result.get("otp", ""))
        summary = summarize_result(result, show_sensitive=self.show_sensitive.get())
        self._set_result(summary)
        self.logger.info("Descifrado OK. OTP derivado: %s", result.get("otp"))
        self.logger.info("Envelope SHA256: %s", result.get("envelope_sha256"))

    def _on_decrypt_err(self, exc: Exception) -> None:
        self.state.otp_result = ""
        msg = str(exc)
        self._set_result(
            "ERROR: no se pudo descifrar/derivar OTP.\n\n"
            f"Detalle: {msg}\n\n"
            "Causas comunes:\n"
            "- La llave privada NO corresponde al QR (esperado para QR reales sin la llave correcta).\n"
            "- QR/envelope inválido o corrupto.\n"
            "- Formato de llave incorrecto/contraseña incorrecta.\n\n"
            "Para QR real de dispositivo se requiere la llave privada autorizada correspondiente o flujo autorizado."
        )
        self.logger.error("Descifrado falló: %s", msg)

    # --- demo round-trip ---
    def run_demo(self) -> None:
        if not messagebox.askyesno(
            "Demo laboratorio",
            "Esto generará una llave RSA-4096 de laboratorio y un QR/envelope sintético, "
            "luego lo descifrará para demostrar el round-trip.\n\n"
            "NO usa datos reales de dispositivo. ¿Continuar?",
        ):
            return
        self._set_result("Ejecutando demo de laboratorio (generando llave RSA-4096 + QR sintético)...")
        self.logger.info("Demo laboratorio: iniciando (generación de llave RSA-4096 puede tardar unos segundos)...")

        def work():
            try:
                key, _pem, _pub = demo_core.generate_lab_keypair()
                sim = demo_core.simulate_demo(key)
                result = decode_qr_text(sim["qr_content"], key)
                self.after(0, lambda: self._on_demo_ok(key, sim, result))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_demo_err(e))

        threading.Thread(target=work, daemon=True, name="demo-worker").start()

    def _on_demo_ok(self, key: rsa.RSAPrivateKey, sim: dict, result: dict) -> None:
        # Load key into session
        self._private_key = key
        self._key_info = private_key_info(key, "(demo-lab-generada-en-memoria)")
        self.state.private_key_path = "(demo-lab-generada-en-memoria)"
        self.state.private_key_obj = key
        fp = self._key_info.get("public_spki_sha256")
        self.key_status.configure(text="Llave cargada: (demo laboratorio en memoria)")
        self._set_text(self.key_meta,
                       f"Llave DEMO generada en memoria (no guardada en disco).\n"
                       f"Bits: {self._key_info.get('bits')}\n"
                       f"SHA256 SPKI pública: {fp}\n"
                       f"Coincide con firmware ZZI8: {self._key_info.get('matches_documented_zzi8_firmware_public')}\n\n"
                       f"Úsala solo para pruebas de laboratorio.")

        # Set QR into shared state and notify main window/panel
        from lab_ui.core.qr_inspect import inspect_qr_text
        try:
            info = inspect_qr_text(sim["qr_content"])
        except Exception:
            info = {"qr_content_length": sim.get("qr_content_length"), "envelope_bytes": 541}
        self.state.set_qr(sim["qr_content"], "demo-laboratorio", info)
        if self.on_qr_loaded:
            self.on_qr_loaded(sim["qr_content"], "demo-laboratorio", info)

        self._last_result = result
        self.state.otp_result = str(result.get("otp", ""))
        summary = summarize_result(result, show_sensitive=self.show_sensitive.get())
        extra = (
            "\n\n[DEMO LABORATORIO]\n"
            f"QR sintético generado (no dispositivo real).\n"
            f"OTP esperado por simulador: {sim.get('otp')}\n"
            f"OTP obtenido por decodificador: {result.get('otp')}\n"
            f"Coinciden: {sim.get('otp') == result.get('otp')}\n"
            f"Envelope SHA256: {sim.get('envelope_sha256')}\n"
        )
        self._set_result(summary + extra)
        self.logger.info("Demo laboratorio OK. OTP simulado=%s OTP decodificado=%s match=%s",
                         sim.get('otp'), result.get('otp'), sim.get('otp') == result.get('otp'))
        self.logger.info("QR sintético cargado en estado (fuente: demo-laboratorio).")

    def _on_demo_err(self, exc: Exception) -> None:
        self._set_result(f"ERROR en demo laboratorio: {exc}")
        self.logger.error("Demo laboratorio falló: %s", exc)

    # --- helpers ---
    def _set_text(self, widget: tk.Text, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _set_result(self, text: str) -> None:
        self._set_text(self.result, text)
