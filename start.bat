@echo off
title Campus Canteen - DevOps Project
cd /d "%~dp0"

echo.
echo  ==========================================
echo    Campus Canteen - starting all services
echo  ==========================================
echo.
docker compose up -d --build
if errorlevel 1 (
    echo.
    echo  [ERROR] Docker failed to start. Is Docker Desktop running?
    pause
    exit /b 1
)

echo.
echo  Waiting for the app to become ready...
set /a tries=0
:wait
set /a tries+=1
curl -s -o nul -f http://localhost:8080/health
if not errorlevel 1 goto ready
if %tries% geq 60 (
    echo  [ERROR] App did not start. Run: docker compose logs app
    pause
    exit /b 1
)
timeout /t 2 /nobreak >nul
goto wait

:ready
echo.
echo  ==========================================
echo    ALL SERVICES ARE UP
echo  ==========================================
echo.
echo    Canteen (students) : http://localhost:8080
echo    Kitchen board      : http://localhost:8080/kitchen
echo    Grafana dashboard  : http://localhost:3000   (admin / admin)
echo    Prometheus alerts  : http://localhost:9090/alerts
echo    Alertmanager       : http://localhost:9093
echo.
echo    Lunch rush demo    : rush.bat
echo    Stop everything    : stop.bat
echo.
start "" http://localhost:8080
start "" http://localhost:8080/kitchen
start "" http://localhost:3000
