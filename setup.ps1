# setup.ps1 — Installer & Verifikasi 1-Klik SynchTech Solution Accounting (Windows)
# Aman dijalankan berulang kali; langkah yang sudah siap akan dilewati/diperbarui ringan.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$VenvDir = Join-Path $BackendDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

Write-Host "=== Setup SynchTech Solution Accounting v2.0 ===" -ForegroundColor Cyan

# 1. Pastikan Python tersedia
if (-not (Get-Command python -ErrorAction SilentlyContinue) -and -not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python 3.11+ belum terpasang. Silakan pasang dari https://www.python.org/downloads/ terlebih dahulu."
}
$SysPython = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }

# 2. Buat & isi virtualenv backend
if (-not (Test-Path $VenvPython)) {
    Write-Host "[1/5] Membuat virtual environment backend (.venv)..." -ForegroundColor Yellow
    & $SysPython -m venv $VenvDir
} else {
    Write-Host "[1/5] Virtual environment backend sudah tersedia." -ForegroundColor Green
}

Write-Host "[2/5] Memasang / memperbarui dependensi backend..." -ForegroundColor Yellow
& $VenvPython -m pip install --upgrade pip -q
& $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt") -q

# 3. Siapkan backend/.env bila belum ada
$EnvFile = Join-Path $BackendDir ".env"
$EnvExample = Join-Path $BackendDir ".env.example"
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "[3/5] File backend\.env dibuat dari .env.example." -ForegroundColor Green
} else {
    Write-Host "[3/5] File backend\.env sudah ada." -ForegroundColor Green
}

# 4. Inisialisasi skema & seed database (idempoten)
Write-Host "[4/5] Menyiapkan database & seed data awal..." -ForegroundColor Yellow
Push-Location $BackendDir
try {
    & $VenvPython "seed.py"
} finally {
    Pop-Location
}

# 5. Build frontend React + Vite bila Node.js tersedia
if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
    Write-Host "[5/5] Membangun frontend React (npm install && npm run build)..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
            npm.cmd install
        }
        npm.cmd run build
    } finally {
        Pop-Location
    }
} elseif (Test-Path "C:\Program Files\nodejs\npm.cmd") {
    $env:PATH = "C:\Program Files\nodejs;" + $env:PATH
    Write-Host "[5/5] Membangun frontend React..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
            npm.cmd install
        }
        npm.cmd run build
    } finally {
        Pop-Location
    }
} else {
    Write-Host "[5/5] Node.js tidak ditemukan; melewati build frontend." -ForegroundColor DarkYellow
}

Write-Host ""
Write-Host "Selesai! Jalankan aplikasi dengan klik 2x run.bat" -ForegroundColor Green
