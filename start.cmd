@echo off
rem Starts Destiny 2 Access (the menu reader), and Destiny 2 through Steam
rem if the game is not running yet.
rem Ctrl+Shift+Q in the game turns the reader off.
cd /d "%~dp0"
tasklist /FI "IMAGENAME eq destiny2.exe" | find /I "destiny2.exe" >nul
if errorlevel 1 start "" "steam://rungameid/1085660"
start "" /b ".venv\Scripts\pythonw.exe" src\menus.py
