@echo off
rem Hephaistos'u paket kurmadan calistirir (proje klasorunden).
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m hephaistos.app %*
