@echo off
rem Double-click to start ElecCAD in your browser.
rem Drag a .eccad.json project onto this file to open it.
cd /d "%~dp0"
python -m elecad.app %*
if errorlevel 1 pause
