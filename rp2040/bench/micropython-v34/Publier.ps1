$ErrorActionPreference = 'Stop'
$branch = 'codex/rp2040-rev-c'
$dir = 'rp2040/bench/micropython-v34'
$repo = Join-Path $env:TEMP ('pikvm-' + [guid]::NewGuid())
function Invoke-GitChecked {
    & git @args
    if ($LASTEXITCODE -ne 0) { throw 'Echec Git' }
}
Invoke-GitChecked clone --single-branch --branch $branch https://github.com/BakaPute/pikvm-portable.git $repo
Push-Location $repo
try {
    if (Test-Path $dir) { throw 'Dossier deja present. Aucun ecrasement.' }
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    foreach ($file in @('PiKVM_V3_4.py','RP2040_V3_2.py','README.md')) {
        Copy-Item (Join-Path $PSScriptRoot "$dir/$file") $dir
    }
    Invoke-GitChecked -c core.autocrlf=false add -- $dir
    Invoke-GitChecked diff --cached --check
    Invoke-GitChecked diff --cached --stat
    Invoke-GitChecked commit -m 'Archive le banc MicroPython V3.4 et le chargeur V3.2' -- $dir
    Invoke-GitChecked push origin "HEAD:refs/heads/$branch"
    $sha = Invoke-GitChecked rev-parse HEAD
    $remote = Invoke-GitChecked ls-remote --heads origin "refs/heads/$branch"
    if (($remote -split '\s+')[0] -ne $sha) { throw 'Divergence SHA' }
    Write-Host "SHA confirme $sha"
    Write-Host "https://github.com/BakaPute/pikvm-portable/commit/$sha/checks"
} finally { Pop-Location }
