@echo off
rem Startet das CRM. Voraussetzung: Docker Desktop laeuft.
cd /d "%~dp0"
echo Starte das CRM, beim ersten Mal dauert das einige Minuten ...
start "" cmd /c "timeout /t 25 >nul && start http://localhost:8000"
docker compose up --build
pause
