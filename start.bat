@echo off
rem Startet das CRM. Voraussetzung: Docker Desktop laeuft.
cd /d "%~dp0"
echo.
echo ============================================================
echo  CRM Wirtschaftsfoerderung
type VERSION
echo ============================================================
echo.
echo Raeume alte Versionen auf (falls noch eine laeuft) ...
rem Alles, was die Ports 8000 oder 8025 belegt, stammt von einer aelteren CRM-Version.
for /f %%i in ('docker ps -q --filter "publish=8000"') do docker stop %%i >nul
for /f %%i in ('docker ps -q --filter "publish=8025"') do docker stop %%i >nul
echo Baue und starte diese Version, das dauert beim ersten Mal einige Minuten ...
echo Der Browser oeffnet sich gleich von selbst. Unten auf jeder Seite steht die Version.
start "" cmd /c "timeout /t 40 >nul && start http://localhost:8000"
docker compose up --build --remove-orphans
pause
