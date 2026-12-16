from __future__ import annotations

from dataclasses import asdict
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SIM = _REPO_ROOT / "tools" / "d2_otp_simulator.py"

_mod = None


def _load():
    spec = spec_from_file_location("_lab_d2_otp_simulator", _SIM)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo cargar el simulador: {_SIM}")
    mod = module_from_spec(spec)
    import sys as _sys
    _sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _sim():
    global _mod
    if _mod is None:
        _mod = _load()
    return _mod


def generate_lab_keypair() -> tuple[rsa.RSAPrivateKey, bytes, bytes]:
    """Return (private_key, private_pem, public_der)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_der = key.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return key, private_pem, public_der


def simulate_demo(private_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    """Create a synthetic demo QR/envelope using the given private key's public key.

    Uses the same deterministic lab profile as `d2_otp_simulator.py --demo`.
    """
    m = _sim()
    params = m.DeviceParameters(
        model="D2-LAB",
        sw_version="LAB0000000001",
        did="LAB_DEVICE_000000001",
        un="LAB_UN",
        serial="LAB_SERIAL",
        imei="000000000000000",
        pid=m.DEFAULT_PID,
    )
    nonce = bytes(range(1, 33))  # deterministic demo nonce (matches --demo-nonce)
    public_key = private_key.public_key()
    si, body, nonce_b64 = m.build_si(params, nonce)
    header = si[: m.PUBLIC_HEADER_SIZE]
    ciphertext = m.rsa_encrypt_body(public_key, body)
    envelope = header + ciphertext
    qr_content = __import__("base64").b64encode(envelope).decode("ascii")
    otp_data = m.calculate_otp(si, nonce)

    public_der = public_key.public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    import hashlib
    return {
        "mode": "laboratorio-demo",
        "parameters": asdict(params),
        "nonce_hex": nonce.hex(),
        "nonce_base64": nonce_b64,
        "body": body.decode("ascii"),
        "public_header": header.decode("ascii"),
        "si": si.decode("ascii"),
        "public_key_sha256": hashlib.sha256(public_der).hexdigest(),
        "ciphertext_sha256": hashlib.sha256(ciphertext).hexdigest(),
        "envelope_hex": envelope.hex(),
        "envelope_sha256": hashlib.sha256(envelope).hexdigest(),
        "qr_content": qr_content,
        "qr_content_length": len(qr_content),
        "otp": otp_data["otp"],
        "hmac_sha256_hex": otp_data["digest"].hex(),
        "dynamic_offset": otp_data["offset"],
        "selected_digest_bytes_hex": otp_data["selected"].hex(),
        "truncated_31bit_value": otp_data["binary_31bit"],
        "note": "Sesión sintética de laboratorio. NO es un QR real de dispositivo.",
    }
