from __future__ import annotations

import base64
import hashlib
import time
from dataclasses import asdict
from typing import Any, Callable, Optional

from cryptography.hazmat.primitives.asymmetric import rsa

from lab_ui.core.qr_decode import _tool  # reuse loaded tool module

LogFn = Callable[[str], None]


def _log(cb: Optional[LogFn], msg: str) -> None:
    if cb:
        cb(msg)


def derive_step_by_step(qr_text: str, private_key: rsa.RSAPrivateKey,
                        log: Optional[LogFn] = None) -> dict[str, Any]:
    """Derive OTP while emitting step-by-step logs. Returns decode dict."""
    m = _tool()
    _log(log, "[1/8] Normalizando/validando envelope QR (Base64, 724 chars)...")
    envelope = m.decode_envelope(qr_text)
    _log(log, f"      Envelope OK: {len(envelope)} bytes, sha256={hashlib.sha256(envelope).hexdigest()}")

    _log(log, "[2/8] Parseando header público (29 bytes)...")
    header_bytes = envelope[:m.PUBLIC_HEADER_SIZE]
    ciphertext = envelope[m.PUBLIC_HEADER_SIZE:]
    header = m.parse_public_header(header_bytes)
    _log(log, f"      Header: {header.raw}")
    _log(log, f"      protocol={header.protocol} version={header.protocol_version} pid={header.pid} sw={header.sw_version} body_len={header.declared_body_length}")

    _log(log, "[3/8] Separando ciphertext RSA (512 bytes)...")
    _log(log, f"      Ciphertext: {len(ciphertext)} bytes sha256={hashlib.sha256(ciphertext).hexdigest()}")

    _log(log, "[4/8] Descifrando RSA-OAEP (SHA-1 / MGF1-SHA1) con llave privada...")
    t0 = time.time()
    body = m.decrypt_body(private_key, ciphertext)
    dt = time.time() - t0
    _log(log, f"      Descifrado OK en {dt:.3f}s. Body: {len(body)} bytes")

    _log(log, "[5/8] Parseando BODY (PID:model:SW:DID:UN:SN:IMEI:Base64(nonce))...")
    fields, nonce = m.parse_body(body, header)
    _log(log, f"      Campos: pid={fields.pid} model={fields.model} sw={fields.sw_version}")
    _log(log, f"      Identificadores: DID={_mask(fields.did)} UN={_mask(fields.un)} SN={_mask(fields.serial)} IMEI={_mask(fields.imei)}")
    _log(log, f"      Nonce: {len(nonce)} bytes hex={_mask(nonce.hex(),4,4)}")

    _log(log, "[6/8] Construyendo SI = header || body ...")
    si = header_bytes + body
    _log(log, f"      SI: {len(si)} bytes sha256={hashlib.sha256(si).hexdigest()}")

    _log(log, "[7/8] Calculando HMAC-SHA256(key=nonce, msg=SI) + truncamiento dinámico...")
    otp_data = m.calculate_otp(si, nonce)
    _log(log, f"      HMAC-SHA256: {_mask(otp_data['digest'].hex(),8,8)}")
    _log(log, f"      Offset dinámico (último byte & 0x0F): {otp_data['offset']}")
    _log(log, f"      Bytes seleccionados: {otp_data['selected'].hex()}")
    _log(log, f"      Valor 31-bit: {otp_data['binary_31bit']}")
    _log(log, f"      OTP = valor % 100000000 = {otp_data['otp']}")

    _log(log, "[8/8] Resultado final")
    _log(log, f"      OTP (8 dígitos): {otp_data['otp']}")

    result = m.decode_qr(qr_text, private_key)  # canonical result object
    return asdict(result)


def _mask(s: str, a: int = 2, b: int = 2) -> str:
    if len(s) <= a + b:
        return '*' * len(s)
    return s[:a] + ('*' * min(len(s) - a - b, 24)) + s[-b:]


def rsa_bruteforce_simulation(qr_text: str, max_attempts: int = 3,
                              stop_flag: Optional[Callable[[], bool]] = None,
                              log: Optional[LogFn] = None) -> dict[str, Any]:
    """Educational simulation: demonstrates why RSA-4096 brute force is infeasible.

    Does NOT attempt to break the real key. It (1) logs the key-space math and
    (2) optionally tries decrypting with a few freshly generated WRONG RSA-4096
    keys to show OAEP fails. max_attempts is hard-capped.
    """
    m = _tool()
    cap = max(0, min(int(max_attempts), 5))
    _log(log, "=== SIMULACIÓN EDUCATIVA: fuerza bruta RSA-4096 (NO VIABLE) ===")
    _log(log, "IMPORTANTE: esto NO rompe RSA real. Solo demuestra inviabilidad.")
    _log(log, "")
    _log(log, "Espacio de claves RSA-4096:")
    _log(log, "  - Módulo n de ~4096 bits (producto de dos primos ~2048 bits).")
    _log(log, "  - Espacio de búsqueda de factores/primos: del orden de 2^2048 (inabarcable).")
    _log(log, "  - Comparación: ~2^256 ya supera estimaciones de átomos en el universo observable.")
    _log(log, "  - Incluso probando 10^18 claves/segundo, 2^128 intentos tomarían ~10^13 años.")
    _log(log, "  - Conclusión: fuerza bruta contra RSA-4096/OAEP es computacionalmente inviable.")
    _log(log, "")
    _log(log, "Nota: el OTP final es de 8 dígitos (10^8 combinaciones), pero NO se puede")
    _log(log, "probar contra el QR porque el nonce está dentro del cuerpo CIFRADO con RSA.")
    _log(log, "Primero habría que romper RSA para obtener el nonce/SI; por eso no hay atajo.")
    _log(log, "")

    if not qr_text:
        _log(log, "No hay QR cargado. La demo de intentos fallidos se omite.")
        return {"attempts": 0, "success": False, "reason": "no-qr"}

    envelope = m.decode_envelope(qr_text)
    ciphertext = envelope[m.PUBLIC_HEADER_SIZE:]
    _log(log, f"QR cargado: envelope {len(envelope)} bytes. Se harán {cap} intentos con llaves INCORRECTAS (demo).")
    _log(log, "(Generar una llave RSA-4096 puede tardar varios segundos por intento.)")

    attempts = 0
    failures = 0
    for i in range(cap):
        if stop_flag and stop_flag():
            _log(log, "Simulación detenida por el usuario.")
            break
        attempts += 1
        _log(log, f"Intento {attempts}/{cap}: generando llave RSA-4096 aleatoria (incorrecta)...")
        t0 = time.time()
        wrong_key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
        gen_dt = time.time() - t0
        _log(log, f"  Llave generada en {gen_dt:.2f}s. Intentando descifrar OAEP...")
        t1 = time.time()
        try:
            m.decrypt_body(wrong_key, ciphertext)
            # Should never happen for a wrong key
            _log(log, "  RESULTADO INESPERADO: descifró (colisión extremadamente improbable).")
            return {"attempts": attempts, "success": True, "reason": "unexpected"}
        except Exception:
            dec_dt = time.time() - t1
            failures += 1
            _log(log, f"  Falló OAEP en {dec_dt:.3f}s (esperado: llave incorrecta).")

    _log(log, "")
    _log(log, f"Resumen: {attempts} intentos, {failures} fallos OAEP (todos esperados), 0 éxitos.")
    _log(log, "Conclusión: sin la llave privada correspondiente (o servicio autorizado), no hay descifrado.")
    return {"attempts": attempts, "success": False, "failures": failures}
