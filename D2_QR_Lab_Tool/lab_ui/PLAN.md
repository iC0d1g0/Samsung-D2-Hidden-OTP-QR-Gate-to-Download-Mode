# Plan: herramienta gráfica de laboratorio (Tkinter)

## Alcance y principio de laboratorio

- **Base existente a reutilizar (no reescribir):** `tools/inspect_qr.py` (validar envelope), `tools/d2_qr_decode.py` (descifrar+derivar OTP con llave privada), `tools/d2_otp_simulator.py` (generar sesión sintética), `tools/render_qr.py` (QR v30/H), `tools/key_info.py`, `public-keys/` y evidencia en `images/` + `evidence/zzi8/`.
- **Límite real (documentado en el repo):** un QR real de dispositivo solo se “lee” (se obtiene el OTP) si se dispone de la **llave privada RSA correspondiente** o de un flujo autorizado; la llave pública incluida (`public-keys/zzi8-d2-otp-public.der`) no descifra retos reales. La herramienta debe marcar esto explícitamente.
- **Ajustes de seguridad necesarios:**
  - **Paso 5 (RSA “fuerza bruta”):** RSA-4096/OAEP no es viable por fuerza bruta. El plan lo convierte en modo laboratorio honesto: (a) descifrado real cuando se aporta la llave privada correcta; (b) simulación educativa que calcula/explica el espacio de claves y registra en el log por qué la fuerza bruta es inviable (sin intentar romper retos reales). Opcionalmente “prueba de claves” solo sobre un conjunto pequeño de claves de laboratorio que el usuario cargue.
  - **Paso 4 (Odin/desbloqueo):** no automatizar bypass. Implementar solo un lanzador opcional de herramienta externa configurada por el usuario (ruta + confirmación + disclaimer), con registro en log; el flujo de desbloqueo queda como procedimiento externo documentado por el usuario.
  - **Paso 6 (servidor):** stub desconectado por defecto (sin endpoint real).

## Estructura propuesta

```text
lab_ui/
  app.py                 # punto de entrada Tkinter
  ui/
    main_window.py       # shell: navegación + panel imagen + consola
    assistant_panel.py   # paso 1
    qr_panel.py          # paso 2
    key_panel.py         # paso 3
    odin_panel.py        # paso 4
    crypto_panel.py      # paso 5
    server_panel.py      # paso 6
  core/
    qr_decode.py         # adapta lógica de tools/d2_qr_decode.py (importable)
    qr_inspect.py        # adapta tools/inspect_qr.py
    camera.py            # captura/decodificación
    keyring.py           # carga/huella de llaves (key_info)
    odin_launcher.py     # lanzamiento externo seguro
    server_client.py     # stub validación
  assets.py              # rutas a images/ y examples/
  logging_bus.py         # cola de logs -> Text widget (thread-safe)
```

- Reutilización: extraer funciones puras de `tools/d2_qr_decode.py`/`inspect_qr.py` a `core/` (o importarlas) para no duplicar protocolo.
- Dependencias (añadir `tools/requirements-gui.txt`): `cryptography`, `qrcode[pil]`, `Pillow` (ya usadas), `opencv-python` (cámara/QR) o `pyzbar`+`opencv`; Tkinter viene con Python.

## Diseño GUI (Tkinter, amigable)

- **Layout:** `ttk.Notebook` (o barra lateral) con 6 pestañas en orden; panel derecho fijo con **visor de imagen de evidencia** (Pillow) + descripción; panel inferior **Consola (Text, read-only)** con scroll y timestamps.
- **Consola/log:** `logging` + `queue.Queue` -> `after()` para volcar mensajes al `Text` (seguro con cámara/hilos). Botones: limpiar, copiar, guardar log. Niveles INFO/WARN/ERROR.
- **Estado compartido:** `AppState` (qr_text, envelope_info, key_path, otp_result, modo_lab/real) visible entre pestañas.
- **UX:** botones grandes, estado por paso (pendiente/listo/error), validaciones en línea, nunca bloquear UI (cámara/crypto en hilo).

## Plan por pasos

### 1) Asistente “Revelar modo QR” (guía visual)
- Contenido: pasos tomados de `docs/usage.md`/`README.md` (mantener Power, secuencia VolUp x8 / VolDown x5 / VolUp x9; menú, DONE/BACK/POWER OFF; 3 intentos).
- **Imágenes de evidencia mostradas (por subpaso):** `images/d2-screen.jpg` (pantalla D2), `images/d2-screen-top.jpg` (detalle), `images/otp-screen.jpg` / `images/otp-qr-screen.jpg` (pantalla QR/OTP), `images/flowchart.png` (flujo completo). Botones Anterior/Siguiente con texto explicativo.
- Salida: marca “pantalla QR visible” y habilita paso 2. Sin acciones invasivas sobre el dispositivo.

### 2) Lector de QR (cámara -> dato)
- Botón “Abrir cámara” (selector de índice) usando OpenCV; vista previa en Tkinter; detección con `cv2.QRCodeDetector()` (o pyzbar) hasta leer payload.
- Al capturar: normalizar (`strip`), validar con `inspect_qr` (724 chars Base64, 541B, header `D201`, SHA256). Mostrar resumen (header, tamaños, fingerprint) y **no** mostrar datos sensibles innecesarios.
- Alternativas: “Cargar desde archivo/texto” (`examples/qr-envelope.txt`) y “pegar texto”; “Cargar imagen QR” (decodificar imagen estática). Guardar `qr_text` en estado y log.
- Manejo: cámara ocupada, sin QR, QR inválido (mensaje claro), cierre limpio del hilo.

### 3) Agregar clave privada > validar contra QR
- Cargar llave privada (PEM/DER, password opcional en diálogo); mostrar solo huella/metadata (reusar `key_info`/hash) y confirmar “es llave de laboratorio” vs coincide con pública conocida cuando aplique.
- Acción “Validar/Descifrar”: llamar núcleo de `d2_qr_decode.decode_qr()`; si coincide, mostrar OTP (8 dígitos) y campos recuperados enmascarados; si falla, explicar (llave no corresponde / formato / body inválido).
- **Caso real:** si el usuario carga una llave que no corresponde al QR del firmware, mostrar error esperado y remitir al límite (se necesita llave/servicio autorizado). Opción “usar demo laboratorio”: generar par (`generate_lab_keys`) + simular (`d2_otp_simulator --demo`) para round-trip end-to-end.

### 4) Iniciar Odin para desbloqueo (modo seguro)
- Campo para ruta del ejecutable/herramienta externa (configurable, vacía por defecto) + botón “Examinar” + “Iniciar” con doble confirmación y disclaimer (“acción externa, bajo responsabilidad/autorización del usuario; no automatiza el desbloqueo”).
- Registrar en log comando/ruta seleccionada y hora; lanzar con `subprocess.Popen` sin argumentos ocultos. Detectar SO (Odin es Windows) y avisar si no aplica.
- Mostrar checklist previo (evidencia/backup/autorización) en texto, no instrucciones de bypass.

### 5) Función RSA (laboratorio) + log del proceso
- Dos submodos visibles:
  - **(A) Descifrado válido (real en lab):** usa la llave privada cargada sobre el QR cargado (mismo núcleo del paso 3) y registra cada etapa en consola (envelope -> header -> RSA-OAEP -> body/nonce -> HMAC-SHA256 -> truncamiento -> OTP). Es la función que “calcula/deriva” el resultado correcto.
  - **(B) Simulación de fuerza bruta (educativa, no destructiva):** NO intenta romper RSA-4096. Calcula y muestra en log el espacio de claves (~2^4096), estimación de tiempo/costo, y ejecuta una demo acotada (p. ej. intenta N claves aleatorias/inválidas contra el envelope y muestra “fallo de descifrado OAEP” por intento, con contador/tiempo) para evidenciar inviabilidad. Límite de N configurable y tope duro; corre en hilo con botón “Detener”.
- Dejar claro en UI: “para QR real se requiere llave privada autorizada o servicio autorizado”.

### 6) Validar cifrado con server (por implementar)
- Panel “stub”: campos endpoint/token (deshabilitados o modo mock), botón “Validar (mock)” que muestre el payload que se enviaría (hash/fingerprint, nunca secretos) y responda “no implementado / pendiente”.
- Definir interfaz `ServerValidator.validate(envelope_hash, metadata)` para enchufar implementación futura; loguear solicitud/respuesta simulada.

## Flujo de datos (integración)

`Asistente (guía)` -> `QR texto` (cámara/archivo) -> `inspect_qr` valida -> `clave privada` carga -> `d2_qr_decode` descifra+deriva OTP -> (opcional) `Odin launcher` / `server stub`.

Modo demo interno: `generate_lab_keys` -> `d2_otp_simulator` -> `render/inspect` -> `d2_qr_decode` (round-trip verificable).

## Pruebas y criterios de aceptación

- Unitarias sobre `core/` con fixtures existentes: `examples/qr-envelope.txt` (inspección OK) y round-trip sintético con llaves de `generate_lab_keys`.
- Prueba GUI manual: navegación 6 pasos, imágenes visibles, consola registra cada acción, cámara abre/cierra sin congelar UI, error claro ante llave incorrecta.
- Criterio clave: en modo laboratorio (llave+QR generados por el simulador) el OTP mostrado coincide; en modo QR real sin llave privada, la herramienta lo reporta como no descifrable (sin falsos positivos).

## Entregables por fases

1. Fase 1: shell Tkinter + consola + asistente con imágenes.
2. Fase 2: lector QR (archivo/texto primero, cámara después) + inspección.
3. Fase 3: carga de llave + descifrado/OTP (reuso `d2_qr_decode`) + modo demo round-trip.
4. Fase 4: panel RSA (derivación paso a paso + simulación educativa de fuerza bruta con tope).
5. Fase 5: lanzador Odin configurable + stub servidor + empaquetado/docs (`python -m lab_ui.app`).
