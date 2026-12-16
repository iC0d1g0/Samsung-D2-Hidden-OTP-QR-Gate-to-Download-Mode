#!/usr/bin/env bash
set -euo pipefail

# D2 QR Lab Tool - portable setup/launcher (Linux/macOS)
# Place this script next to D2_QR_Lab_Tool.zip and run it.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIP_NAME="D2_QR_Lab_Tool.zip"
ZIP_PATH="$SCRIPT_DIR/$ZIP_NAME"
APP_DIR="$SCRIPT_DIR/D2_QR_Lab_Tool"
VENV_DIR="$APP_DIR/.venv"
LOG_FILE="$APP_DIR/setup.log"

say() { printf "\n[setup] %s\n" "$*"; }
warn() { printf "\n[setup][WARN] %s\n" "$*" >&2; }
err() { printf "\n[setup][ERROR] %s\n" "$*" >&2; }

have_cmd() { command -v "$1" >/dev/null 2>&1; }

pause_if_tty() {
  if [ -t 0 ]; then
    printf "\nPresiona Enter para cerrar..."
    read -r _ || true
  fi
}

trap 'err "Falló la instalación/ejecución. Revisa $LOG_FILE (si existe)."; pause_if_tty' ERR

mkdir -p "$SCRIPT_DIR"

if [ -d "$APP_DIR" ] && [ -f "$APP_DIR/lab_ui/app.py" ]; then
  say "Carpeta ya existe: $APP_DIR (se valida y se ejecuta)."
else
  if [ ! -f "$ZIP_PATH" ]; then
    err "No se encontró $ZIP_NAME en: $SCRIPT_DIR"
    err "Coloca el .zip junto a este script y vuelve a ejecutar."
    exit 1
  fi
  say "Encontrado $ZIP_NAME. Descomprimiendo en $APP_DIR ..."
  mkdir -p "$APP_DIR"
  if have_cmd unzip; then
    unzip -o -q "$ZIP_PATH" -d "$APP_DIR"
  elif have_cmd python3; then
    python3 -m zipfile -e "$ZIP_PATH" "$APP_DIR"
  elif have_cmd python; then
    python -m zipfile -e "$ZIP_PATH" "$APP_DIR"
  else
    err "No hay 'unzip' ni 'python' para descomprimir. Instala unzip o Python y reintenta."
    exit 1
  fi
fi

# Handle zip that contains a top-level folder
if [ ! -f "$APP_DIR/lab_ui/app.py" ]; then
  found="$(find "$APP_DIR" -maxdepth 3 -type f -path '*/lab_ui/app.py' | head -n 1 || true)"
  if [ -n "$found" ]; then
    APP_DIR="$(cd "$(dirname "$found")/.." && pwd)"
    VENV_DIR="$APP_DIR/.venv"
    LOG_FILE="$APP_DIR/setup.log"
    say "Ruta de app detectada: $APP_DIR"
  fi
fi

if [ ! -f "$APP_DIR/lab_ui/app.py" ]; then
  err "No se encontró lab_ui/app.py dentro de $APP_DIR. El ZIP no tiene la estructura esperada."
  exit 1
fi

mkdir -p "$APP_DIR"
touch "$LOG_FILE"

ensure_python() {
  if have_cmd python3; then PYTHON_BIN="$(command -v python3)"; return 0; fi
  if have_cmd python; then PYTHON_BIN="$(command -v python)"; return 0; fi

  say "Python no está instalado. Intentando instalar..."
  OS="$(uname -s)"
  case "$OS" in
    Darwin)
      if have_cmd brew; then
        say "Instalando Python con Homebrew..."
        brew install python
      else
        say "Homebrew no encontrado. Descargando instalador oficial de Python para macOS..."
        PKG_URL="https://www.python.org/ftp/python/3.12.8/python-3.12.8-macos11.pkg"
        PKG_PATH="$SCRIPT_DIR/python-installer.pkg"
        if have_cmd curl; then
          curl -L "$PKG_URL" -o "$PKG_PATH"
        elif have_cmd wget; then
          wget -O "$PKG_PATH" "$PKG_URL"
        else
          err "No se encontró curl/wget para descargar Python."
          exit 1
        fi
        say "Ejecutando instalador (puede pedir contraseña de administrador)..."
        sudo installer -pkg "$PKG_PATH" -target /
      fi
      ;;
    Linux)
      if have_cmd apt-get; then
        sudo apt-get update
        sudo apt-get install -y python3 python3-venv python3-pip python3-tk unzip
      elif have_cmd dnf; then
        sudo dnf install -y python3 python3-pip python3-tkinter unzip
      elif have_cmd yum; then
        sudo yum install -y python3 python3-pip python3-tkinter unzip
      elif have_cmd pacman; then
        sudo pacman -Sy --noconfirm python python-pip tk unzip
      elif have_cmd zypper; then
        sudo zypper --non-interactive install python3 python3-pip python3-tk unzip
      else
        err "No se pudo detectar un gestor de paquetes. Instala Python 3 manualmente y reintenta."
        exit 1
      fi
      ;;
    *)
      err "Sistema no soportado automáticamente: $OS. Instala Python 3 y reintenta."
      exit 1
      ;;
  esac

  if have_cmd python3; then PYTHON_BIN="$(command -v python3)"; return 0; fi
  if have_cmd python; then PYTHON_BIN="$(command -v python)"; return 0; fi
  err "Python no quedó disponible después de la instalación."
  exit 1
}

ensure_python
say "Usando Python: $PYTHON_BIN"
"$PYTHON_BIN" --version | tee -a "$LOG_FILE"

# Create venv
if [ ! -x "$VENV_DIR/bin/python" ]; then
  say "Creando entorno virtual..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  say "Entorno virtual ya existe."
fi

VPY="$VENV_DIR/bin/python"
say "Actualizando pip..."
"$VPY" -m pip install --upgrade pip >>"$LOG_FILE" 2>&1 || warn "No se pudo actualizar pip (continuando)."

say "Instalando requisitos..."
REQ_FILES=()
[ -f "$APP_DIR/tools/requirements-gui.txt" ] && REQ_FILES+=("$APP_DIR/tools/requirements-gui.txt")
[ -f "$APP_DIR/tools/requirements.txt" ] && REQ_FILES+=("$APP_DIR/tools/requirements.txt")
[ -f "$APP_DIR/requirements.txt" ] && REQ_FILES+=("$APP_DIR/requirements.txt")

if [ ${#REQ_FILES[@]} -eq 0 ]; then
  warn "No se encontró archivo requirements. Instalando paquetes base..."
  "$VPY" -m pip install cryptography qrcode Pillow opencv-python >>"$LOG_FILE" 2>&1
else
  for req in "${REQ_FILES[@]}"; do
    say " - pip install -r $(basename "$req")"
    "$VPY" -m pip install -r "$req" >>"$LOG_FILE" 2>&1
  done
fi

# Create desktop shortcut
create_shortcut() {
  OS="$(uname -s)"
  DESKTOP="$HOME/Desktop"
  [ -d "$DESKTOP" ] || DESKTOP="$HOME"
  if [ "$OS" = "Darwin" ]; then
    LAUNCHER="$DESKTOP/D2 QR Lab Tool.command"
    cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
cd "$APP_DIR"
"$VPY" -m lab_ui.app
EOF
    chmod +x "$LAUNCHER"
    say "Acceso directo creado: $LAUNCHER"
  else
    LAUNCHER="$DESKTOP/D2-QR-Lab-Tool.desktop"
    cat > "$LAUNCHER" <<EOF
[Desktop Entry]
Type=Application
Name=D2 QR Lab Tool
Comment=Herramienta de laboratorio D2 QR/OTP
Exec="$VPY" -m lab_ui.app
Path=$APP_DIR
Terminal=false
Icon=utilities-terminal
Categories=Utility;
EOF
    chmod +x "$LAUNCHER"
    say "Acceso directo creado: $LAUNCHER"
  fi
}

create_shortcut || warn "No se pudo crear el acceso directo (puedes ejecutar manualmente)."

say "Iniciando D2 QR Lab Tool..."
cd "$APP_DIR"
exec "$VPY" -m lab_ui.app
