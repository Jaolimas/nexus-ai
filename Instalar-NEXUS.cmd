@echo off
rem Dois cliques aqui instalam a NEXUS AI e criam os atalhos na area de trabalho.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows\nexus.ps1" -Action install %*
exit /b %ERRORLEVEL%
