from __future__ import annotations

import logging
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from lab_ui.core.crypto_lab import derive_step_by_step, rsa_bruteforce_simulation
from lab_ui.state import AppState


class CryptoPanel(ttk.Frame):
    """Step 5: step-by-step derivation + educational brute-force simulation."""

    def __init__(self, master: tk.Misc, logger: logging.Logger, state: AppState):
        super().__init__(master, padding=8)
        self.logger = logger
        self.state = state
        self._busy = False
        self._stop = False
        self._build()

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ttk.Label(self, text="RSA laboratorio: derivación paso a paso / simulación educativa",
                           font=("TkDefaultFont", 12, "bold"))
        header.grid(row=0, column=0, sticky="w", pady=(0, 8))

        box = ttk.LabelFrame(self, text="Acciones (usan el QR y la llave privada cargados en pestañas 2 y 3)")
        box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        for c in range(6):
            box.columnconfigure(c, weight=1)

        ttk.Button(box, text="Derivar OTP (paso a paso, log)", command=self.run_derive).grid(
            row=0, column=0, padx=6, pady=6, sticky="ew")
        ttk.Label(box, text="Intentos demo fuerza bruta (máx 5):").grid(row=0, column=1, sticky="e")
        self.attempts = tk.StringVar(value="2")
        ttk.Spinbox(box, from_=0, to=5, width=4, textvariable=self.attempts).grid(row=0, column=2, sticky="w", padx=4)
        self.btn_bruteforce = ttk.Button(box, text="Simular fuerza bruta (educativo)", command=self.run_bruteforce)
        self.btn_bruteforce.grid(row=0, column=3, padx=6, pady=6, sticky="ew")
        self.btn_stop = ttk.Button(box, text="Detener", command=self.stop, state="disabled")
        self.btn_stop.grid(row=0, column=4, padx=6, pady=6, sticky="w")

        self.status = ttk.Label(box, text="Estado: listo.", foreground="#444444")
        self.status.grid(row=1, column=0, columnspan=5, sticky="w", padx=6, pady=(0, 6))

        note = (
            "A) 'Derivar OTP' descifra con la llave privada cargada y muestra cada etapa en consola (real en laboratorio). "
            "B) 'Fuerza bruta' es SOLO simulación educativa: RSA-4096 no es rompible por fuerza bruta; "
            "demuestra fallos OAEP con llaves incorrectas y explica por qué. NO intenta romper retos reales."
        )
        ttk.Label(box, text=note, wraplength=1100, justify="left", foreground="#7a3d00").grid(
            row=2, column=0, columnspan=6, sticky="w", padx=6, pady=(0, 6))

        # output
        out = ttk.LabelFrame(self, text="Salida / resumen")
        out.grid(row=2, column=0, sticky="nsew")
        out.columnconfigure(0, weight=1)
        out.rowconfigure(0, weight=1)
        self.output = tk.Text(out, wrap="word")
        self.output.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        scroll = ttk.Scrollbar(out, orient="vertical", command=self.output.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=6)
        self.output.configure(yscrollcommand=scroll.set)
        self._set_output(
            "Usa este panel para ver el proceso en consola.\n\n"
            "- Derivación paso a paso: requiere QR cargado (pestaña 2) y llave privada (pestaña 3).\n"
            "- Simulación fuerza bruta: educativa; usa el QR cargado para mostrar intentos fallidos con llaves incorrectas.\n\n"
            "El resultado detallado se registra en la consola inferior."
        )

    def _ui_log(self, msg: str) -> None:
        # Marshal to UI thread for the output box; logger is already thread-safe.
        def append():
            self.output.configure(state="normal")
            self.output.insert("end", msg + "\n")
            self.output.see("end")
            self.output.configure(state="disabled")
        self.after(0, append)

    def run_derive(self) -> None:
        if self._busy:
            return
        if not self.state.qr_text:
            messagebox.showwarning("Falta QR", "Carga un QR en la pestaña 2.")
            return
        key = getattr(self.state, "private_key_obj", None)
        if key is None:
            messagebox.showwarning("Falta llave", "Carga una llave privada en la pestaña 3 (o usa la demo).")
            return
        self._busy = True
        self._stop = False
        self.btn_stop.configure(state="disabled")
        self.status.configure(text="Estado: derivando paso a paso...")
        self._set_output("Derivación en progreso... (ver consola)\n")
        self.logger.info("=== Derivación paso a paso iniciada ===")

        qr = self.state.qr_text
        def work():
            try:
                def log(msg):
                    self.logger.info(msg)
                    self._ui_log(msg)
                res = derive_step_by_step(qr, key, log=log)
                self.after(0, lambda: self._done(f"OTP DERIVADO: {res.get('otp')}\n(SHA256 envelope: {res.get('envelope_sha256')})"))
            except Exception as exc:
                self.after(0, lambda e=exc: self._done(f"ERROR: {e}", error=True))

        threading.Thread(target=work, daemon=True, name="crypto-derive").start()

    def run_bruteforce(self) -> None:
        if self._busy:
            return
        try:
            n = int(self.attempts.get())
        except ValueError:
            n = 2
        n = max(0, min(n, 5))
        if not self.state.qr_text:
            messagebox.showwarning("Falta QR", "Carga un QR en la pestaña 2 (o usa demo en pestaña 3).")
            return
        if not messagebox.askyesno(
            "Simulación educativa",
            "Esto NO rompe RSA-4096. Generará llaves INCORRECTAS y mostrará fallos OAEP "
            f"({n} intentos máx) para demostrar inviabilidad.\n\n¿Continuar?",
        ):
            return
        self._busy = True
        self._stop = False
        self.btn_stop.configure(state="normal")
        self.btn_bruteforce.configure(state="disabled")
        self.status.configure(text="Estado: simulación educativa en curso...")
        self._set_output("Simulación educativa en progreso... (ver consola)\n")
        self.logger.info("=== Simulación fuerza bruta (educativa) iniciada ===")

        qr = self.state.qr_text
        def work():
            try:
                def log(msg):
                    self.logger.info(msg)
                    self._ui_log(msg)
                res = rsa_bruteforce_simulation(qr, max_attempts=n, stop_flag=lambda: self._stop, log=log)
                self.after(0, lambda: self._done(f"Simulación finalizada. intentos={res.get('attempts')} fallos={res.get('failures')} exito={res.get('success')}"))
            except Exception as exc:
                self.after(0, lambda e=exc: self._done(f"ERROR: {e}", error=True))

        threading.Thread(target=work, daemon=True, name="crypto-bruteforce").start()

    def stop(self) -> None:
        self._stop = True
        self.logger.info("Solicitud de detención enviada a simulación...")
        self.status.configure(text="Estado: deteniendo...")

    def _done(self, msg: str, error: bool = False) -> None:
        self._busy = False
        self.btn_stop.configure(state="disabled")
        self.btn_bruteforce.configure(state="normal")
        self.status.configure(text="Estado: error." if error else "Estado: listo.")
        if error:
            self.logger.error(msg)
        else:
            self.logger.info(msg)
        self._ui_log("")
        self._ui_log(msg)

    def _set_output(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")
