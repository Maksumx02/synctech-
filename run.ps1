# run.ps1 — Peluncur 1-Klik SynchTech Solution Accounting
# Menyalakan FastAPI (melayani API + frontend/dist) bila belum berjalan lalu membuka browser.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$Url = "http://127.0.0.1:8000"
$HealthUrl = "$Url/api/health"

if (-not (Test-Path $VenvPython)) {
    Write-Host "Environment backend belum terpasang. Jalankan setup.bat terlebih dahulu." -ForegroundColor Red
    exit 1
}

function Test-ServerReady {
    try {
        $res = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        return ($res.status -eq "ok")
    } catch {
        return $false
    }
}

if (Test-ServerReady) {
    Write-Host "Server sudah aktif di $Url — membuka browser..." -ForegroundColor Green
    Start-Process $Url
    exit 0
}

Write-Host "Menyalakan server SynchTech Solution Accounting..." -ForegroundColor Cyan
$proc = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $BackendDir `
    -PassThru

for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-ServerReady) {
        Write-Host "Server siap! Membuka $Url" -ForegroundColor Green
        Start-Process $Url
        Write-Host "Tutup jendela server (atau tekan CTRL+C di jendela uvicorn) untuk mematikan aplikasi." -ForegroundColor Gray
        exit 0
    }
}

Write-Host "Server belum merespons dalam 15 detik. Periksa jendela uvicorn (PID $($proc.Id))." -ForegroundColor Yellow
