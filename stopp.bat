@echo off
rem Stoppt das CRM. Die Daten bleiben erhalten.
cd /d "%~dp0"
docker compose down
pause
