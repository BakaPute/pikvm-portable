$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = (Get-Command python -ErrorAction Stop).Source
$dependencies = Join-Path $env:LOCALAPPDATA 'PiKVM-Preview\dependencies'
& $python -c 'import PIL, qrcode' 2>$null
if ($LASTEXITCODE -ne 0) {
    New-Item -ItemType Directory -Force -Path $dependencies | Out-Null
    & $python -m pip install --target $dependencies Pillow qrcode==8.2
    if ($LASTEXITCODE -ne 0) { throw 'Installation des dépendances impossible.' }
    $env:PYTHONPATH = $dependencies
}
Set-Location $root
Write-Host 'Aperçu de démonstration disponible sur http://127.0.0.1:8770/'
& $python tests/oled_lab.py
