@echo off
echo PlexusPro Web Server
echo ====================
echo.
echo Starting server at http://localhost:8000
echo Press Ctrl+C to stop
echo.
cd /d "%~dp0"
python serve.py
pause
