from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class AppState:
    """Shared state across panels."""

    qr_text: str = ""
    qr_source: str = ""  # camera/file/text/image
    envelope_info: dict[str, Any] = field(default_factory=dict)
    private_key_path: str = ""
    otp_result: str = ""
    mode: str = "laboratorio"  # laboratorio | real
    private_key_obj: Any = None  # RSA private key object (in-memory only)

    def set_qr(self, text: str, source: str, info: dict[str, Any]) -> None:
        self.qr_text = text
        self.qr_source = source
        self.envelope_info = dict(info)

    def clear_qr(self) -> None:
        self.qr_text = ""
        self.qr_source = ""
        self.envelope_info = {}
