@echo off
cd /d "%~dp0"
set "ADB=adb"
if exist "%ANDROID_HOME%\platform-tools\adb.exe" set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
if exist "D:\code\AndroidSDK\platform-tools\adb.exe" set "ADB=D:\code\AndroidSDK\platform-tools\adb.exe"
"%ADB%" -d reverse tcp:8787 tcp:8787
if errorlevel 1 echo Connect one physical Android device with USB debugging enabled and allow the computer.
pause