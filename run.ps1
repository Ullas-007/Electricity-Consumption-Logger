# Starts the Flask REST API (port 5000) and Streamlit frontend (port 8501)
$ErrorActionPreference = "Stop"

$PythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Write-Host "Starting Electricity Consumption Logger..." -ForegroundColor Cyan
Write-Host "  Backend API : http://127.0.0.1:5000/api/health" -ForegroundColor Gray
Write-Host "  Frontend UI : http://127.0.0.1:8501" -ForegroundColor Gray

$apiProcess = Start-Process -FilePath $PythonExe -ArgumentList "-m", "backend.app" -WorkingDirectory $PSScriptRoot -PassThru
Start-Sleep -Seconds 2

try {
    & $PythonExe -m streamlit run "frontend/app.py" --server.port 8501 --server.headless true
}
finally {
    if ($apiProcess -and -not $apiProcess.HasExited) {
        Stop-Process -Id $apiProcess.Id -Force
        Write-Host "Stopped Flask API process." -ForegroundColor Gray
    }
}
