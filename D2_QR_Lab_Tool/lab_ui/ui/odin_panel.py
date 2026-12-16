from __future__ import annotations

import logging
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from lab_ui.core.firmware_extract import extract_firmware
from lab_ui.core.odin_launcher import is_windows, launch_tool, validate_tool_path
from lab_ui.state import AppState


class OdinPanel(ttk.Frame):
    """Step 4: firmware extraction (documented chain) + optional external tool launcher."""

    def __init__(self, master: tk.Misc, logger: logging.Logger, state: AppState):
        super().__init__(master, padding=8)
        self.logger = logger
        self.state = state
        self._busy = False
        self._build()

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ttk.Label(self, text="Firmware / Odin (extracción + lanzador externo)",
                           font=("TkDefaultFont", 12, "bold"))
        header.grid(row=0, column=0, sticky="w", pady=(0, 8))

        # --- extraction box ---
        ex = ttk.LabelFrame(self, text="Extraer firmware (cadena documentada)")
        ex.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        for c in range(4):
            ex.columnconfigure(c, weight=1)

        ttk.Label(ex, text="Archivo firmware (ABL/ELF/volume .bin/.img):").grid(row=0, column=0, sticky="w", padx=6, pady=(6, 2))
        self.fw_path = tk.StringVar()
        ttk.Entry(ex, textvariable=self.fw_path).grid(row=1, column=0, columnspan=3, sticky="ew", padx=6)
        ttk.Button(ex, text="Seleccionar...", command=self.pick_firmware).grid(row=1, column=3, sticky="ew", padx=6)

        ttk.Label(ex, text="Nombre de dispositivo (nombre de carpeta):").grid(row=2, column=0, sticky="w", padx=6, pady=(8, 2))
        self.device_name = tk.StringVar(value="SM-XXXX")
        ttk.Entry(ex, textvariable=self.device_name).grid(row=3, column=0, sticky="ew", padx=6)

        ttk.Label(ex, text="Carpeta base de salida:").grid(row=2, column=1, sticky="w", padx=6, pady=(8, 2))
        default_out = str(Path(__file__).resolve().parents[2] / "extractions")
        self.out_dir = tk.StringVar(value=default_out)
        ttk.Entry(ex, textvariable=self.out_dir).grid(row=3, column=1, columnspan=2, sticky="ew", padx=6)
        ttk.Button(ex, text="Examinar...", command=self.pick_out_dir).grid(row=3, column=3, sticky="ew", padx=6)

        btns = ttk.Frame(ex)
        btns.grid(row=4, column=0, columnspan=4, sticky="w", padx=6, pady=8)
        self.btn_extract = ttk.Button(btns, text="Extraer firmware (LinuxLoader/PEs)", command=self.run_extract)
        self.btn_extract.pack(side="left")
        ttk.Button(btns, text="Abrir carpeta de salida", command=self.open_out_dir).pack(side="left", padx=6)

        chain = (
            "Cadena documentada: 1) leer ABL/ELF  2) extraer payload LZMA (offset doc. 0x1078)  "
            "3) descomprimir  4) ubicar _FVH  5) carve PE/COFF (MZ/PE)  6) identificar LinuxLoader.efi "
            "(draw_qrcode/display_otp_mode)  7) guardar LinuxLoader.efi + readme.txt."
        )
        ttk.Label(ex, text=chain, wraplength=1100, justify="left", foreground="#444444").grid(
            row=5, column=0, columnspan=4, sticky="w", padx=6, pady=(0, 6))

        # --- result box ---
        res = ttk.LabelFrame(self, text="Resultado de extracción")
        res.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        res.columnconfigure(0, weight=1)
        res.rowconfigure(0, weight=1)
        self.result = tk.Text(res, wrap="word")
        self.result.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        scroll = ttk.Scrollbar(res, orient="vertical", command=self.result.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=6)
        self.result.configure(yscrollcommand=scroll.set)
        self._set_result(
            "Selecciona un firmware y pulsa 'Extraer firmware'.\n\n"
            "Salida esperada (carpeta <nombre_dispositivo>/):\n"
            "  - LinuxLoader.efi (módulo identificado)\n"
            "  - mod_XXXXXXXX_*.pe (módulos PE tallados)\n"
            "  - readme.txt (datos, hashes, offsets, cadena de extracción)\n\n"
            "Nota: extracción best-effort basada en el documento; verifica hashes con el manifiesto de evidencia."
        )

        # --- odin launcher box ---
        od = ttk.LabelFrame(self, text="Lanzar herramienta externa (Odin / otra) — opcional, modo seguro")
        od.grid(row=3, column=0, sticky="ew")
        od.columnconfigure(1, weight=1)
        ttk.Label(od, text="Ruta de herramienta:").grid(row=0, column=0, sticky="w", padx=6, pady=6)
        self.tool_path = tk.StringVar()
        ttk.Entry(od, textvariable=self.tool_path).grid(row=0, column=1, sticky="ew", padx=6, pady=6)
        ttk.Button(od, text="Examinar...", command=self.pick_tool).grid(row=0, column=2, padx=6, pady=6)
        ttk.Button(od, text="Iniciar herramienta", command=self.launch_tool).grid(row=0, column=3, padx=6, pady=6)
        warn = (
            "Advertencia: esto solo lanza un ejecutable externo elegido por el usuario. "
            "No automatiza bypass/desbloqueo. Úsalo solo con autorización y bajo tu responsabilidad. "
            + ("(Odin es típicamente Windows; SO actual no es Windows)" if not is_windows() else "")
        )
        ttk.Label(od, text=warn, foreground="#7a3d00", wraplength=1100, justify="left").grid(
            row=1, column=0, columnspan=4, sticky="w", padx=6, pady=(0, 6))

    # --- actions ---
    def pick_firmware(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleccionar firmware (ABL/ELF/bin/img/lz4 ya descomprimido externamente)",
            filetypes=[("Firmware/bin", "*.bin *.img *.elf *.mbn *.tar *.md5"), ("Todos", "*.*")],
        )
        if path:
            self.fw_path.set(path)
            # suggest device name from filename
            name = Path(path).stem
            if self.device_name.get().strip() in ("", "SM-XXXX"):
                self.device_name.set(name)

    def pick_out_dir(self) -> None:
        path = filedialog.askdirectory(title="Seleccionar carpeta base de salida")
        if path:
            self.out_dir.set(path)

    def open_out_dir(self) -> None:
        p = Path(self.out_dir.get()).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        try:
            import os, sys, subprocess
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(p)])
            elif os.name == "nt":
                os.startfile(str(p))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(p)])
        except Exception as exc:
            messagebox.showerror("No se pudo abrir", str(exc))

    def run_extract(self) -> None:
        if self._busy:
            return
        fw = Path(self.fw_path.get().strip()).expanduser()
        device = self.device_name.get().strip()
        out_base = Path(self.out_dir.get().strip()).expanduser()
        if not fw.is_file():
            messagebox.showerror("Firmware no válido", f"Selecciona un archivo de firmware válido:\n{fw}")
            return
        if not device:
            messagebox.showerror("Falta nombre", "Indica el nombre del dispositivo (se usará como carpeta).")
            return
        if (out_base / device).exists():
            if not messagebox.askyesno("Carpeta existe", f"La carpeta ya existe:\n{out_base / device}\n\n¿Continuar y sobrescribir archivos generados?"):
                return

        self._busy = True
        self.btn_extract.configure(state="disabled")
        self._set_result("Extrayendo... (ver consola para el proceso detallado)")
        self.logger.info("=== Extracción de firmware iniciada ===")
        self.logger.info("Fuente: %s", fw)
        self.logger.info("Dispositivo/carpeta: %s", device)
        self.logger.info("Salida base: %s", out_base)

        def work():
            try:
                summary = extract_firmware(fw, out_base, device, log=self.logger.info)
                self.after(0, lambda: self._on_extract_ok(summary))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_extract_err(e))

        threading.Thread(target=work, daemon=True, name="firmware-extract").start()

    def _on_extract_ok(self, summary: dict) -> None:
        self._busy = False
        self.btn_extract.configure(state="normal")
        out = summary.get("output_dir")
        modules = summary.get("modules", [])
        linux = summary.get("linuxloader")
        lines = ["EXTRACCIÓN COMPLETADA", f"Carpeta: {out}", f"README: {summary.get('readme')}", ""]
        lines.append(f"Módulos PE encontrados: {len(modules)}")
        for m in modules:
            lines.append(f" - {m.get('name')} | offset=0x{m.get('offset',0):x} size=0x{m.get('size',0):x} sha256={m.get('sha256')} tipo={m.get('kind')}")
        lines.append("")
        if linux:
            lines.append("LinuxLoader identificado:")
            lines.append(f"  nombre: {linux.get('name')}")
            lines.append(f"  canónico: LinuxLoader.efi")
            lines.append(f"  sha256: {linux.get('sha256')}")
            lines.append(f"  offset: 0x{linux.get('offset',0):x}  size: 0x{linux.get('size',0):x}")
        else:
            lines.append("LinuxLoader: NO identificado automáticamente (revisa módulos/readme).")
        lines.append("")
        lines.append("Archivos clave guardados: LinuxLoader.efi y readme.txt (en la carpeta del dispositivo).")
        self._set_result("\n".join(lines))
        self.logger.info("=== Extracción completada: %s ===", out)

    def _on_extract_err(self, exc: Exception) -> None:
        self._busy = False
        self.btn_extract.configure(state="normal")
        self._set_result(f"ERROR en extracción: {exc}\n\nRevisa la consola para el detalle.")
        self.logger.error("Extracción falló: %s", exc)

    # --- launcher ---
    def pick_tool(self) -> None:
        path = filedialog.askopenfilename(
            title="Seleccionar herramienta externa (ej. Odin)",
            filetypes=[("Ejecutables", "*.exe *.bin *.app *"), ("Todos", "*.*")],
        )
        if path:
            self.tool_path.set(path)

    def launch_tool(self) -> None:
        path = self.tool_path.get().strip()
        ok, msg = validate_tool_path(path)
        if not ok:
            messagebox.showerror("Ruta inválida", msg)
            return
        if not messagebox.askyesno(
            "Confirmar lanzamiento externo",
            f"Se lanzará la herramienta externa:\n{path}\n\n"
            "Esto NO automatiza el desbloqueo/bypass. La herramienta es externa y bajo tu responsabilidad.\n"
            "¿Continuar?",
            icon="warning",
        ):
            return
        try:
            proc = launch_tool(path)
            self.logger.info("Herramienta externa lanzada: %s (pid=%s)", path, proc.pid)
            messagebox.showinfo("Lanzado", f"Herramienta lanzada (pid={proc.pid}).\nRevisa la consola/log.")
        except Exception as exc:
            self.logger.error("No se pudo lanzar herramienta: %s", exc)
            messagebox.showerror("Error al lanzar", str(exc))

    def _set_result(self, text: str) -> None:
        self.result.configure(state="normal")
        self.result.delete("1.0", "end")
        self.result.insert("1.0", text)
        self.result.configure(state="disabled")
