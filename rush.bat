@echo off
title Lunch Rush Simulator
cd /d "%~dp0"
start "" http://localhost:3000
docker compose --profile demo run --rm lunch-rush
pause
