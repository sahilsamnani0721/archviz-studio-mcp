@echo off
setlocal
if not defined BLENDER set "BLENDER=C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
if not exist "%BLENDER%" (
  echo Set BLENDER to the path of blender.exe
  exit /b 1
)
"%BLENDER%" --python "%~dp0blender_host.py"

