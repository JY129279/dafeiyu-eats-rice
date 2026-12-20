@echo off
set "HERE=%~dp0"
if exist "%HERE%runtime\pythonw.exe" (
    start "" "%HERE%runtime\pythonw.exe" "%HERE%大肥鱼爱吃米饭.pyw"
) else (
    start "" pythonw "%HERE%大肥鱼爱吃米饭.pyw"
)
