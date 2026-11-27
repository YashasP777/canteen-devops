@echo off
cd /d "%~dp0"
docker compose down
echo  All services stopped. Your data is kept.
