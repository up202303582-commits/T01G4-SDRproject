# Setup do recetor (Windows) - instala tudo e deixa o master a funcionar
#
#   powershell -ExecutionPolicy Bypass -File Master\setup.ps1
#
# O que faz:
#   1. encontra o conda (radioconda); se nao houver, descarrega e instala o radioconda
#   2. garante gnuradio 3.10 + gr-ieee802-11 + gr-foo
#   3. garante um ficheiro de amostras em recordings\ (extrai o zip das gravacoes, se o encontrar)
#   4. aponta o input_file do master.grc ao ficheiro
#
# Nao precisa de hardware: o master le IQ gravado.

param(
    [switch]$SkipPackages,
    [string]$Recordings = ""
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "== master 802.11a/g/p - setup ==" -ForegroundColor Cyan
Write-Host "pasta: $here"

function Find-Conda {
    $cands = @(
        "$env:USERPROFILE\radioconda\Scripts\conda.exe",
        "$env:USERPROFILE\miniconda3\Scripts\conda.exe",
        "$env:USERPROFILE\anaconda3\Scripts\conda.exe"
    )
    foreach ($c in $cands) { if (Test-Path $c) { return $c } }
    $cmd = Get-Command conda.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$conda = Find-Conda
if ($conda) {
    Write-Host "conda: $conda"
} else {
    Write-Host "conda nao encontrado - a descarregar radioconda..." -ForegroundColor Yellow
    $api = "https://api.github.com/repos/radioconda/radioconda-installer/releases/latest"
    $rel = Invoke-RestMethod -Uri $api -Headers @{ "User-Agent" = "cdig-setup" }
    $asset = $rel.assets | Where-Object { $_.name -like "*Windows-x86_64.exe" } | Select-Object -First 1
    if (-not $asset) { throw "nao encontrei o instalador radioconda para Windows" }
    $exe = Join-Path $env:TEMP $asset.name
    Write-Host "  a descarregar $($asset.name) (~600 MB, pode demorar)"
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $exe
    Write-Host "  a instalar em $env:USERPROFILE\radioconda (silencioso)"
    Start-Process -FilePath $exe -ArgumentList "/S", "/D=$env:USERPROFILE\radioconda" -Wait
    $conda = "$env:USERPROFILE\radioconda\Scripts\conda.exe"
    if (-not (Test-Path $conda)) { throw "instalacao do radioconda falhou" }
}

$root = Split-Path -Parent $conda
$python = Join-Path $root "python.exe"
$grcc = Join-Path $env:USERPROFILE "radioconda\Scripts\grcc.exe"
if (-not (Test-Path $python)) {
    $python = "$env:USERPROFILE\radioconda\python.exe"
    $grcc = "$env:USERPROFILE\radioconda\Scripts\grcc.exe"
}

$need = $true
if (Test-Path $python) {
    & $python -c "import gnuradio, ieee802_11, foo" 2>$null
    if ($LASTEXITCODE -eq 0) { $need = $false; Write-Host "dependencias ja instaladas." -ForegroundColor Green }
}
if ($need) {
    if ($SkipPackages) { Write-Host "aviso: -SkipPackages, salto a instalacao" -ForegroundColor Yellow }
    else {
        Write-Host "a instalar gnuradio + gr-ieee802-11 + gr-foo (conda-forge/ryanvolz)..."
        & $conda install -y -c conda-forge -c ryanvolz "gnuradio=3.10" gnuradio-ieee802_11 gnuradio-foo
        if ($LASTEXITCODE -ne 0) { throw "conda install falhou (ver a mensagem acima)" }
        & $python -c "import gnuradio, ieee802_11, foo"
        if ($LASTEXITCODE -ne 0) { throw "os modulos continuam a nao importar" }
    }
}

# --- gravacoes -------------------------------------------------------------
$recDir = Join-Path $here "recordings"
$clip = Join-Path $recDir "clip_ch6_20msps.bin"
if (-not (Test-Path $clip)) {
    New-Item -ItemType Directory -Force -Path $recDir | Out-Null
    $zip = Get-ChildItem -Path @("$env:USERPROFILE\Downloads", $here) -Filter "Wifi_Project_Baseband_recordings*.zip" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($zip) {
        Write-Host "a extrair $($zip.Name) (3.7 GB descomprimidos)..." -ForegroundColor Yellow
        Expand-Archive -Path $zip.FullName -DestinationPath $recDir -Force
        $sample = Join-Path $recDir "Wifi_Project_Baseband_recordings\Sample2_20MHz_Channel6.bin"
        if (Test-Path $sample) {
            Write-Host "a cortar um clip de 12 MB (a partir da amostra 3e6) para o repositorio..."
            $fs = [System.IO.File]::OpenRead($sample)
            $fs.Seek(24000000, "Begin") | Out-Null
            $out = [System.IO.File]::Create($clip)
            $buf = New-Object byte[] 1048576
            $left = 12000000
            while ($left -gt 0) {
                $n = $fs.Read($buf, 0, [Math]::Min($buf.Length, $left))
                if ($n -le 0) { break }
                $out.Write($buf, 0, $n)
                $left -= $n
            }
            $out.Close(); $fs.Close()
        }
    } else {
        Write-Host "aviso: nao encontrei o zip das gravacoes; o master fica sem ficheiro de entrada" -ForegroundColor Yellow
    }
}
if (Test-Path $clip) { Write-Host "amostras: $clip" -ForegroundColor Green }

# --- ficheiro de entrada do master ----------------------------------------
$target = $clip
if ($Recordings -ne "") {
    if (Test-Path $Recordings) { $target = (Resolve-Path $Recordings).Path }
    else { Write-Host "aviso: -Recordings $Recordings nao existe" -ForegroundColor Yellow }
}
if (Test-Path $target) {
    & $python (Join-Path $here "tools\point_input.py") $target
} else {
    Write-Host "sem ficheiro de amostras: edita o bloco input_file no master.grc" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "pronto. Para correr:" -ForegroundColor Cyan
Write-Host "  powershell -ExecutionPolicy Bypass -File `"$here\run.ps1`""
Write-Host "  ou abrir master.grc no GNU Radio Companion e carregar em Run"
