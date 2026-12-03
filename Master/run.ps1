# Gera e corre o master a partir do master.grc (Windows)
#
#   powershell -ExecutionPolicy Bypass -File Master\run.ps1
#
# Gera Master\master.py e corre-o. A consola mostra o campo snr de cada trama; o pcap
# (Master\cdig_80211a.pcap) e o socket 52001 ficam a funcionar enquanto o fluxo correr.

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

function Find-Tool([string]$name) {
    foreach ($c in @("$env:USERPROFILE\radioconda\Scripts\$name", "$env:USERPROFILE\miniconda3\Scripts\$name")) {
        if (Test-Path $c) { return $c }
    }
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$grcc = Find-Tool "grcc.exe"
$python = Find-Tool "python.exe"
if (-not $python) {
    foreach ($p in @("$env:USERPROFILE\radioconda\python.exe", "$env:USERPROFILE\miniconda3\python.exe")) {
        if (Test-Path $p) { $python = $p; break }
    }
}
if (-not $python -or -not $grcc) {
    throw "GNU Radio nao encontrado. Corre primeiro: powershell -ExecutionPolicy Bypass -File `"$here\setup.ps1`""
}

Push-Location $here
try {
    & $grcc -o $here (Join-Path $here "master.grc")
    if ($LASTEXITCODE -ne 0) { throw "o grcc falhou (ver a mensagem acima)" }
    & $python -u (Join-Path $here "master.py")
} finally {
    Pop-Location
}
