# lab_ui (fase 1)

Herramienta gráfica de laboratorio (Tkinter) para el flujo D2 QR/OTP.

## Fase 1 implementada

- Shell gráfico con 6 pestañas (flujo completo planificado).
- **Paso 1 (Asistente):** guía paso a paso para revelar el modo QR, mostrando las imágenes de evidencia del proyecto (`images/`).
- **Consola/log:** panel inferior con timestamps, copiar/limpiar.
- Pasos 2-6 como placeholders (ver `PLAN.md`).

## Ejecutar

Desde la raíz del repositorio:

```sh
python3 -m lab_ui.app
```

Dependencias: Python 3 + Tkinter + Pillow (`pip install -r tools/requirements.txt`).
Tkinter viene incluido en la mayoría de instalaciones de Python; en macOS/Windows suele estar disponible por defecto.

## Nota de laboratorio

Esta herramienta es de apoyo educativo/laboratorio. Un QR real de dispositivo solo puede
descifrarse/derivarse con la llave privada RSA correspondiente o mediante un flujo autorizado.
La llave pública incluida en `public-keys/` no descifra retos reales.
