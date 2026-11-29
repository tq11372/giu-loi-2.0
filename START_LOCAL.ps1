# Khởi động nhanh toàn bộ hệ thống Giữ Lời 2.0 trên Windows (không cần Docker)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== Khởi động Backend FastAPI + Z3 Solver tại http://127.0.0.1:8000 ===" -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\backend'; uv run uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload"

Start-Sleep -Seconds 2
Write-Host "=== Khởi động Frontend Web Studio tại http://localhost:3000 ===" -ForegroundColor Green
Set-Location "$Root\frontend"
npm run dev
