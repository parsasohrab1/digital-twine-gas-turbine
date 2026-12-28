Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

# Script to stop Digital Twin Gas Turbine System

Write-Host "≡ƒ¢æ Stopping Digital Twin Gas Turbine System..." -ForegroundColor Yellow
Write-Host ""

try {
    docker-compose down
    Write-Host ""
    Write-Host "Γ£à Services stopped successfully!" -ForegroundColor Green
} catch {
    Write-Host "Γ¥î Error stopping services" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "≡ƒÆí To remove volumes as well, run: docker-compose down -v" -ForegroundColor Cyan
