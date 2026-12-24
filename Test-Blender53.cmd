@echo off
cd /d "%~dp0"
set "PATH=%ProgramFiles%\Blender Foundation\Blender 5.3;%PATH%"
blender --version | findstr /B /C:"Blender 5.3." || goto fail
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
.venv\Scripts\python.exe -u smoke_test.py > test-result.txt 2>&1
if errorlevel 1 goto fail
type test-result.txt
pause
exit /b 0
:fail
echo Check Blender 5.3, Python 3.12 and test-result.txt if present.
pause
exit /b 1
