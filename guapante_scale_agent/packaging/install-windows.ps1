<#
Guapante Scale Agent — instalador Windows (plug-and-play, Fase 7).

Qué hace: instala pyserial + pywin32 globalmente, corre el post-install de pywin32 (obligatorio
para que ServiceFramework funcione, no lo hace pip solo), copia una config de ejemplo si no
existe, y registra el servicio de Windows (sin arrancarlo — falta editar la config con los
puertos COM reales, ver el mensaje final).

Requiere PowerShell como Administrador (registrar un servicio de Windows lo exige) y el Python
Install Manager de python.org ya instalado (`winget install 9NQ7512CXL7T`, luego `py install 3.13`)
— ver el .md de instalación paso a paso en el vault del proyecto si falta ese paso previo.

Uso (PowerShell como Administrador):
    powershell -ExecutionPolicy Bypass -File packaging\install-windows.ps1

⚠️ NO VERIFICADO EN WINDOWS REAL — primera vez que se corre fuera de esta sesión (que es Linux).
#>

#Requires -RunAsAdministrator

$ErrorActionPreference = "Stop"

Write-Host "== Guapante Scale Agent -- instalador Windows ==" -ForegroundColor Cyan

$pyCmd = Get-Command py -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    Write-Host "No se encontro el comando 'py' (Python Install Manager)." -ForegroundColor Red
    Write-Host "Instalalo primero:" -ForegroundColor Yellow
    Write-Host "  winget install 9NQ7512CXL7T" -ForegroundColor Yellow
    Write-Host "  py install 3.13" -ForegroundColor Yellow
    exit 1
}
Write-Host "Python detectado: $(py --version)"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectDir = Split-Path -Parent $scriptDir   # .../guapante_scale_agent

Write-Host "Instalando dependencias (pyserial, pywin32) -- instalacion global, no venv..."
& py -m pip install -r (Join-Path $projectDir "requirements-windows.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install fallo" }

Write-Host "Registrando pywin32 (post-install, obligatorio para Windows Services)..."
& py -m pywin32_postinstall -install
if ($LASTEXITCODE -ne 0) { throw "pywin32_postinstall fallo" }

$configDir = "C:\ProgramData\guapante-scale-agent"
$configPath = Join-Path $configDir "config.toml"
if (-not (Test-Path $configDir)) {
    New-Item -ItemType Directory -Path $configDir | Out-Null
}
if (-not (Test-Path $configPath)) {
    Copy-Item (Join-Path $projectDir "config\scale_agent.example.windows.toml") $configPath
    Write-Host "Config creada en $configPath (sin editar todavia)." -ForegroundColor Yellow
} else {
    Write-Host "Config existente en $configPath -- no se sobreescribe."
}

$winServicePath = Join-Path $projectDir "scale_agent\win_service.py"
Write-Host "Registrando el servicio de Windows..."
& py $winServicePath install
if ($LASTEXITCODE -ne 0) { throw "registro del servicio fallo" }

# Por defecto pywin32 registra el servicio corriendo como LocalSystem (la cuenta mas privilegiada
# de Windows). Lo re-configuramos a una cuenta de servicio virtual dedicada -- equivalente Windows
# del usuario de sistema sin privilegios que install-linux.sh ya crea para el lado Linux. No pide
# password (Windows la gestiona sola) y no necesita el permiso "Log on as a service" a mano.
Write-Host "Configurando cuenta de servicio dedicada (NT SERVICE\GuapanteScaleAgent)..."
& sc.exe config GuapanteScaleAgent obj= "NT SERVICE\GuapanteScaleAgent"
if ($LASTEXITCODE -ne 0) { throw "sc.exe config (cuenta de servicio) fallo" }

Write-Host ""
Write-Host "== Instalacion completa. Antes de iniciar el servicio: ==" -ForegroundColor Green
Write-Host "  1. Conecta las basculas y revisa el Administrador de dispositivos (Puertos COM y LPT)"
Write-Host "     para saber que COMx le toca a cada una."
Write-Host "  2. Edita $configPath con esos puertos COM reales."
Write-Host "  3. Inicia el servicio con: py `"$winServicePath`" start"
Write-Host "  4. Logs: Visor de eventos de Windows -> Application -> GuapanteScaleAgent"
Write-Host ""
Write-Host "Nota: el servicio corre como 'NT SERVICE\GuapanteScaleAgent' (cuenta dedicada, no" -ForegroundColor DarkGray
Write-Host "LocalSystem). Si al arrancar falla el acceso al puerto COM, puede ser un permiso de" -ForegroundColor DarkGray
Write-Host "esa cuenta sin confirmar todavia -- avisar para revisar (no hay equivalente Windows" -ForegroundColor DarkGray
Write-Host "al grupo 'dialout' de Linux, en teoria no deberia hacer falta ACL extra)." -ForegroundColor DarkGray
