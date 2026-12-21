@echo off
title Installing Hyper-V on Windows 11 Home Edition

:: Force Admin Elevation
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo Requesting administrator privileges.
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

pushd "%~dp0"
dir /b %SystemRoot%\servicing\Packages\*Hyper-V*.mum >hv-home.txt
for /f %%i in ('findstr /i . hv-home.txt 2^>nul') do dism /online /norestart /add-package:"%SystemRoot%\servicing\Packages\%%i"
del hv-home.txt
Dism /online /enable-feature /featurename:Microsoft-Hyper-V-All /LimitAccess /ALL
echo "Installation finished, please restart your computer to complete the installation."
pause