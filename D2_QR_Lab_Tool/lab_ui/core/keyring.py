from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
except Exception:  # pragma: no cover
    serialization = None  # type: ignore
    rsa = None  # type: ignore

FIRMWARE_PUBLIC_SHA256 = "d66e3eda6f1b6e15172cc4e55958e710aa7708d75b66ba1e75ef293fae51f640"


def load_private_key(path: str | Path, password: bytes | None = None) -> rsa.RSAPrivateKey:
    data = Path(path).read_bytes()
    loaders = (serialization.load_pem_private_key, serialization.load_der_private_key)
    last_err: Exception | None = None
    for loader in loaders:
        try:
            key = loader(data, password=password)
            break
        except Exception as exc:  # noqa: BLE001 - try next format
            last_err = exc
    else:
        raise ValueError(f"No se pudo cargar la llave privada (formato/contraseña): {last_err}")
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("La llave cargada no es RSA.")
    return key


def private_key_info(key: rsa.RSAPrivateKey, path: str | Path) -> dict[str, Any]:
    pub = key.public_key()
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    fp = hashlib.sha256(der).hexdigest()
    return {
        "file": str(path),
        "type": "RSA private key",
        "bits": key.key_size,
        "exponent": pub.public_numbers().e,
        "public_spki_sha256": fp,
        "matches_documented_zzi8_firmware_public": fp == FIRMWARE_PUBLIC_SHA256,
    }


def public_key_info_from_private(key: rsa.RSAPrivateKey) -> dict[str, Any]:
    pub = key.public_key()
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    fp = hashlib.sha256(der).hexdigest()
    return {
        "type": "RSA public key",
        "bits": key.key_size,
        "exponent": pub.public_numbers().e,
        "spki_der_bytes": len(der),
        "spki_der_sha256": fp,
        "matches_documented_zzi8_firmware_public": fp == FIRMWARE_PUBLIC_SHA256,
    }
