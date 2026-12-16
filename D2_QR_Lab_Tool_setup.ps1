<#!
D2 QR Lab Tool - portable setup/launcher (Windows PowerShell)
Place this script next to D2_QR_Lab_Tool.zip and run it.
#>

$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ZipName = 'D2_QR_Lab_Tool.zip'
$ZipPath = Join-Path $ScriptDir $ZipName
$AppDir = Join-Path $ScriptDir 'D2_QR_Lab_Tool'
$VenvDir = Join-Path $AppDir '.venv'
$LogFile = Join-Path $AppDir 'setup.log'

function Say([string]$msg) { Write-Host "`n[setup] $msg" -ForegroundColor Cyan }
function Warn([string]$msg) { Write-Host "`n[setup][WARN] $msg" -ForegroundColor Yellow }
function Err([string]$msg) { Write-Host "`n[setup][ERROR] $msg" -ForegroundColor Red }

function Pause-If-Interactive {
    try {
        if ($Host.Name -ne 'Windows PowerShell ISE Host') {
            Write-Host "`nPresiona Enter para cerrar..." -NoNewline
            [void][System.Console]::ReadLine()
        }
    } catch {}
}

function Ensure-Python {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }

    Say 'Python no está instalado. Descargando instalador oficial...'
    $installerUrl = 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe'
    $installerPath = Join-Path $ScriptDir 'python-installer.exe'
    try {
        Invoke-WebRequest -Uri $installerUrl -OutFile $installerPath -UseBasicParsing
    } catch {
        Err "No se pudo descargar Python automáticamente: $($_.Exception.Message)"
        Err 'Instala Python manualmente desde https://www.python.org/downloads/windows/ y reintenta.'
        throw
    }

    Say 'Ejecutando instalador de Python (espera a que termine)...'
    # Install for current user, add to PATH, include pip/tkinter (tcltk) and launcher.
    $args = @('/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_pip=1', 'Include_tcltk=1', 'SimpleInstall=1')
    $proc = Start-Process -FilePath $installerPath -ArgumentList $args -Wait -PassThru
    if ($proc.ExitCode -ne 0) {
        Warn "Instalador devolvió código $($proc.ExitCode). Intentando modo interactivo..."
        $proc2 = Start-Process -FilePath $installerPath -Wait -PassThru
        if ($proc2.ExitCode -ne 0) { throw "Instalación de Python falló (exit $($proc2.ExitCode))." }
    }

    # Refresh PATH in current session
    $env:Path = [System.Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [System.Environment]::GetEnvironmentVariable('Path','User')
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    throw 'Python no quedó disponible después de la instalación. Cierra y vuelve a ejecutar el script.'
}

try {
    # Unzip if needed
    if ((Test-Path $AppDir) -and (Test-Path (Join-Path $AppDir 'lab_ui\app.py'))) {
        Say "Carpeta ya existe: $AppDir (se valida y se ejecuta)."
    } else {
        if (-not (Test-Path $ZipPath)) {
            Err "No se encontró $ZipName en: $ScriptDir"
            Err 'Coloca el .zip junto a este script y vuelve a ejecutar.'
            exit 1
        }
        Say "Encontrado $ZipName. Descomprimiendo en $AppDir ..."
        if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
        Expand-Archive -Path $ZipPath -DestinationPath $AppDir -Force
    }

    # Handle zip with top-level folder
    if (-not (Test-Path (Join-Path $AppDir 'lab_ui\app.py'))) {
        $found = Get-ChildItem -Path $AppDir -Recurse -Filter 'app.py' -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'lab_ui\\app.py$' } | Select-Object -First 1
        if ($found) {
            $AppDir = Split-Path -Parent (Split-Path -Parent $found.FullName)
            $VenvDir = Join-Path $AppDir '.venv'
            $LogFile = Join-Path $AppDir 'setup.log'
            Say "Ruta de app detectada: $AppDir"
        }
    }

    if (-not (Test-Path (Join-Path $AppDir 'lab_ui\app.py'))) {
        throw "No se encontró lab_ui\app.py dentro de $AppDir. El ZIP no tiene la estructura esperada."
    }

    New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
    New-Item -ItemType File -Force -Path $LogFile | Out-Null

    $Python = Ensure-Python
    Say "Usando Python: $Python"
    & $Python --version | Tee-Object -FilePath $LogFile -Append

    $Vpy = Join-Path $VenvDir 'Scripts\python.exe'
    if (-not (Test-Path $Vpy)) {
        Say 'Creando entorno virtual...'
        & $Python -m venv $VenvDir
    } else {
        Say 'Entorno virtual ya existe.'
    }

    if (-not (Test-Path $Vpy)) { $Vpy = $Python }

    Say 'Actualizando pip...'
    try { & $Vpy -m pip install --upgrade pip *>> $LogFile } catch { Warn "No se pudo actualizar pip (continuando)." }

    Say 'Instalando requisitos...'
    $reqCandidates = @(
        (Join-Path $AppDir 'tools\requirements-gui.txt'),
        (Join-Path $AppDir 'tools\requirements.txt'),
        (Join-Path $AppDir 'requirements.txt')
    )
    $installedAny = $false
    foreach ($req in $reqCandidates) {
        if (Test-Path $req) {
            Say " - pip install -r $(Split-Path -Leaf $req)"
            & $Vpy -m pip install -r $req *>> $LogFile
            $installedAny = $true
        }
    }
    if (-not $installedAny) {
        Warn 'No se encontró requirements. Instalando paquetes base...'
        & $Vpy -m pip install cryptography qrcode Pillow opencv-python *>> $LogFile
    }

    # Desktop shortcut
    try {
        $desktop = [Environment]::GetFolderPath('Desktop')
        if (-not $desktop) { $desktop = Join-Path $env:USERPROFILE 'Desktop' }
        $shortcutPath = Join-Path $desktop 'D2 QR Lab Tool.lnk'
        $wsh = New-Object -ComObject WScript.Shell
        $shortcut = $wsh.CreateShortcut($shortcutPath)
        $shortcut.TargetPath = $Vpy
        $shortcut.Arguments = '-m lab_ui.app'
        $shortcut.WorkingDirectory = $AppDir
        $shortcut.Description = 'D2 QR Lab Tool (laboratorio)'
        $shortcut.Save()
        Say "Acceso directo creado: $shortcutPath"
    } catch {
        Warn "No se pudo crear acceso directo: $($_.Exception.Message)"
    }

    Say 'Iniciando D2 QR Lab Tool...'
    Set-Location $AppDir
    & $Vpy -m lab_ui.app
}
catch {
    Err $_.Exception.Message
    if (Test-Path $LogFile) { Err "Revisa el log: $LogFile" }
    Pause-If-Interactive
    exit 1
}
