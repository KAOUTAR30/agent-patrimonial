# Lance l'API (port 8000) et l'application (port 8501) de l'agent patrimonial, en arrière-plan.
# Équivalent de « make up » sans Docker. Les messages vont dans logs\.
$python = "C:\Users\dtaadmin\anaconda3\envs\pytorch_env_kaoutar\python.exe"
$racine = Split-Path -Parent $PSScriptRoot          # le dossier du projet (parent de deploiement\)
Set-Location $racine
New-Item -ItemType Directory -Force logs | Out-Null

# Les appels vers la VM elle-même (Ollama) ne passent jamais par le proxy de l'entreprise
$env:NO_PROXY = "localhost,127.0.0.1," + $env:NO_PROXY
$env:no_proxy = $env:NO_PROXY

# L'API
Start-Process -FilePath $python -WorkingDirectory $racine -WindowStyle Hidden `
    -ArgumentList "-m", "uvicorn", "api.main:app", "--port", "8000" `
    -RedirectStandardOutput "logs\api.log" -RedirectStandardError "logs\api_erreurs.log"

# L'application du conseiller
Start-Process -FilePath $python -WorkingDirectory $racine -WindowStyle Hidden `
    -ArgumentList "-m", "streamlit", "run", "app/app.py", "--server.port", "8501", "--server.headless", "true", "--browser.gatherUsageStats", "false" `
    -RedirectStandardOutput "logs\app.log" -RedirectStandardError "logs\app_erreurs.log"

Write-Output "Services lancés : API sur http://localhost:8000/docs , application sur http://localhost:8501"
