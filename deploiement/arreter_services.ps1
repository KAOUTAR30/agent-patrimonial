# Arrête l'API et l'application de l'agent patrimonial. Équivalent de « make down » sans Docker.
$cibles = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -like "*uvicorn api.main:app*" -or $_.CommandLine -like "*streamlit run app/app.py*"
}
foreach ($p in $cibles) { Stop-Process -Id $p.ProcessId -Force }
Write-Output "$(@($cibles).Count) service(s) arrêté(s)"
