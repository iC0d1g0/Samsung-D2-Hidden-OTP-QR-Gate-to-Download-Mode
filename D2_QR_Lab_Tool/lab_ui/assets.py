from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
IMAGES_DIR = REPO_ROOT / "images"
EXAMPLES_DIR = REPO_ROOT / "examples"
PUBLIC_KEYS_DIR = REPO_ROOT / "public-keys"

# Evidence images used by the assistant (step order).
ASSISTANT_STEPS = [
    {
        "title": "Paso 1 — Pantalla D2 (punto de partida)",
        "image": IMAGES_DIR / "d2-screen.jpg",
        "text": (
            "Desde la pantalla D2 mantén presionado POWER durante toda la secuencia.\n"
            "No sueltes POWER entre toques. Esta es la pantalla inicial antes del modo oculto."
        ),
    },
    {
        "title": "Paso 2 — Secuencia de teclas (detalle superior)",
        "image": IMAGES_DIR / "d2-screen-top.jpg",
        "text": (
            "Con POWER sostenido, toca las teclas en este orden:\n"
            "  1) Volume Up x8\n"
            "  2) Volume Down x5\n"
            "  3) Volume Up x9\n"
            "Suelta Volume tras cada toque (no lo mantengas). "
            "Una tecla incorrecta o soltar POWER cancela la secuencia: vuelve al paso 1."
        ),
    },
    {
        "title": "Paso 3 — Pantalla oculta QR/OTP",
        "image": IMAGES_DIR / "otp-screen.jpg",
        "text": (
            "Si la secuencia es correcta se abre la pantalla oculta con el QR de sesión, "
            "el campo INPUT y el menú. El QR contiene un reto protegido (RSA) específico de esta sesión; "
            "un lector común solo ve el texto Base64, NO el código OTP."
        ),
    },
    {
        "title": "Paso 4 — QR de sesión (detalle)",
        "image": IMAGES_DIR / "otp-qr-screen.jpg",
        "text": (
            "Usa Volume Up/Down para moverte por el menú y POWER para seleccionar.\n"
            "Menú: 0-9 (agrega dígito, incluye ceros a la izquierda), BACK SPACE (borra), "
            "DONE (envía) y POWER OFF (cancela/reinicia en el firmware analizado).\n"
            "El código esperado tiene 8 dígitos."
        ),
    },
    {
        "title": "Paso 5 — Resultado y advertencias",
        "image": IMAGES_DIR / "flowchart.png",
        "text": (
            "Hay 3 intentos por sesión. Un código correcto permite la confirmación de Download Mode "
            "solo para la sesión actual (no borra la restricción persistente).\n"
            "Al 3er fallo o al reabrir la pantalla se crea una NUEVA sesión: el QR y el OTP cambian.\n"
            "Solicita el código para el QR nuevo a un operador/servicio autorizado."
        ),
    },
]


def existing_steps():
    """Return assistant steps whose image file exists."""
    return [s for s in ASSISTANT_STEPS if Path(s["image"]).is_file()]
