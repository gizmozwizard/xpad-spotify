@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
if errorlevel 1 goto fail
python startup.py
if errorlevel 1 (
 echo Startup registration failed. Run EnableStartup.bat as administrator using your own Windows account.
 pause
 exit /b 1
)
 echo Installation complete. Double-click Launch.vbs to start now.
 pause
 exit /b 0
:fail
 echo Dependency installation failed.
 pause
 exit /b 1
