$env:CONFIG_PATH = "config.json"

if ($args[0] -eq "wipe") {
    Write-Host "Wiping database for development reasons" -ForegroundColor Red
    Remove-Item database\database.db
} 

pipenv run .\main.py