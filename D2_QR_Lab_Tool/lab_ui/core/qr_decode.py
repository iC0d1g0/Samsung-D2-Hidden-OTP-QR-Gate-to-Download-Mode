from __future__ import annotations

from dataclasses import asdict
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa

_REPO_ROOT = Path(__file__).resolve().parents[2]
_TOOL = _REPO_ROOT / "tools" / "d2_qr_decode.py"

_mod = None


def _load_tool():
    spec = spec_from_file_location("_lab_d2_qr_decode", _TOOL)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo cargar el decodificador: {_TOOL}")
    mod = module_from_spec(spec)
    import sys as _sys
    _sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _tool():
    global _mod
    if _mod is None:
        _mod = _load_tool()
    return _mod


def decode_qr_text(qr_content: str, private_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    """Decode and derive OTP from a D2 QR envelope using a private key.

    Returns a JSON-safe dict (dataclasses converted). Raises ValueError on any
    validation/crypto mismatch.
    """
    m = _tool()
    result = m.decode_qr(qr_content, private_key)
    return asdict(result)


def load_private_key(path: str | Path, password: bytes | None = None) -> rsa.RSAPrivateKey:
    m = _tool()
    return m.load_private_key(Path(path), password=password)


def mask_sensitive(value: str, keep_start: int = 2, keep_end: int = 2) -> str:
    if not value:
        return value
    if len(value) <= keep_start + keep_end:
        return "*" * len(value)
    return value[:keep_start] + ("*" * (len(value) - keep_start - keep_end)) + value[-keep_end:]


def summarize_result(data: dict[str, Any], show_sensitive: bool = False) -> str:
    fields = data.get("body_fields", {})
    def maybe(v: Any) -> str:
        s = str(v)
        if show_sensitive:
            return s
        # keep model/sw/pid visible (not secret), mask identifiers/nonce-ish
        return s

    def mask(v: Any) -> str:
        return str(v) if show_sensitive else mask_sensitive(str(v))

    lines = [
        "RESULTADO: DESCIFRADO OK / OTP DERIVADO",
        f"OTP (8 dígitos): {data.get('otp')}",
        "",
        "[Envelope]",
        f"  QR chars: {data.get('qr_content_length')}",
        f"  Envelope bytes: {data.get('envelope_length')}",
        f"  Envelope SHA256: {data.get('envelope_sha256')}",
        f"  Header: {data.get('public_header', {}).get('raw')}",
        f"  Body length declarado: {data.get('public_header', {}).get('declared_body_length')}",
        "",
        "[Body recuperado]",
        f"  PID: {fields.get('pid')}",
        f"  Model: {fields.get('model')}",
        f"  SW: {fields.get('sw_version')}",
        f"  DID: {mask(fields.get('did'))}",
        f"  UN: {mask(fields.get('un'))}",
        f"  SN: {mask(fields.get('serial'))}",
        f"  IMEI: {mask(fields.get('imei'))}",
        f"  Nonce (hex): {mask(data.get('nonce_hex'))}",
        f"  Nonce length: {data.get('nonce_length')} bytes",
        "",
        "[Derivación OTP]",
        f"  HMAC-SHA256: {mask(data.get('hmac_sha256_hex'))}",
        f"  Offset dinámico: {data.get('dynamic_offset')}",
        f"  Bytes seleccionados: {data.get('selected_digest_bytes_hex')}",
        f"  Valor 31-bit: {data.get('truncated_31bit_value')}",
        f"  Módulo: {data.get('otp_modulus')}",
        f"  OTP: {data.get('otp')}",
        "",
        "Nota: resultado válido solo si la llave privada corresponde a este QR/sesión.",
    ]
    if not show_sensitive:
        lines.insert(3, "(Identificadores sensibles enmascarados; marca 'Mostrar sensibles' para verlos.)")
    return "\n".join(lines)
