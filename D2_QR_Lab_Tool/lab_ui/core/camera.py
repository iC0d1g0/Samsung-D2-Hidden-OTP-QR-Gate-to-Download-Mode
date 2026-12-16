from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

try:
    import cv2  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    cv2 = None  # type: ignore


def camera_available() -> tuple[bool, str]:
    if cv2 is None:
        return False, "OpenCV (cv2) no está instalado. Instala: pip install opencv-python"
    return True, "OpenCV disponible"


def decode_qr_from_image_file(path: str) -> str:
    """Decode a QR payload from an image file. Returns text or raises ValueError."""
    ok, reason = camera_available()
    if not ok:
        raise ValueError(reason)
    img = cv2.imread(path)
    if img is None:
        raise ValueError(f"No se pudo abrir la imagen: {path}")
    detector = cv2.QRCodeDetector()
    data, points, _ = detector.detectAndDecode(img)
    if not data:
        # try multi
        retval, decoded_info, points, _ = detector.detectAndDecodeMulti(img)
        if retval and decoded_info:
            data = next((d for d in decoded_info if d), "")
    if not data:
        raise ValueError("No se detectó un QR en la imagen.")
    return data


@dataclass
class CameraFrame:
    rgb_bytes: bytes
    width: int
    height: int


class CameraReader:
    """Background camera QR reader.

    Calls `on_frame` with CameraFrame for preview and `on_qr` when a QR is decoded.
    Calls `on_error` on failures. All callbacks are invoked from the worker thread;
    the UI must marshal them with `after()`.
    """

    def __init__(self, index: int = 0, on_frame: Optional[Callable[[CameraFrame], None]] = None,
                 on_qr: Optional[Callable[[str], None]] = None,
                 on_error: Optional[Callable[[str], None]] = None,
                 on_status: Optional[Callable[[str], None]] = None):
        self.index = index
        self.on_frame = on_frame
        self.on_qr = on_qr
        self.on_error = on_error
        self.on_status = on_status
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="camera-reader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            self.on_status(msg)

    def _run(self) -> None:
        ok, reason = camera_available()
        if not ok:
            if self.on_error:
                self.on_error(reason)
            return
        cap = cv2.VideoCapture(self.index)
        if not cap.isOpened():
            if self.on_error:
                self.on_error(f"No se pudo abrir la cámara índice {self.index}.")
            return
        self._emit_status(f"Cámara {self.index} abierta. Apunta al QR...")
        detector = cv2.QRCodeDetector()
        last_decode = 0.0
        try:
            while not self._stop.is_set():
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.05)
                    continue
                # Preview frame (BGR -> RGB)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w = rgb.shape[:2]
                if self.on_frame:
                    self.on_frame(CameraFrame(rgb_bytes=rgb.tobytes(), width=w, height=h))
                # throttle decode attempts
                now = time.time()
                if now - last_decode > 0.25:
                    last_decode = now
                    data, points, _ = detector.detectAndDecode(frame)
                    if data:
                        self._emit_status("QR detectado.")
                        if self.on_qr:
                            self.on_qr(data)
                        return
                time.sleep(0.03)
        except Exception as exc:  # pragma: no cover
            if self.on_error:
                self.on_error(f"Error de cámara: {exc}")
        finally:
            cap.release()
            self._emit_status("Cámara detenida.")
