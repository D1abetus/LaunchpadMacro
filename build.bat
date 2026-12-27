@echo off
rem Builds LaunchpadMacro.exe, installs it for this user and adds shortcuts.
rem With /build it only builds.
setlocal
cd /d "%~dp0"
set "WORK=%LOCALAPPDATA%\LaunchpadMacro\build"
set "APP=%LOCALAPPDATA%\Programs\LaunchpadMacro"

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=python"
if not defined PY goto nopython

%PY% -m venv "%WORK%\venv" || goto failed
"%WORK%\venv\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary :all: -r requirements.txt "pyinstaller>=6.10" || goto failed
"%WORK%\venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name LaunchpadMacro ^
  --icon "%CD%\launchpad_macro\icon.ico" --add-data "%CD%\launchpad_macro\icon.ico;launchpad_macro" ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 --paths . ^
  --distpath "%WORK%\dist" --workpath "%WORK%\work" --specpath "%WORK%" launchpad_macro\__main__.py || goto failed
if "%~1"=="/build" exit /b 0

if exist "%APP%\LaunchpadMacro.exe" "%APP%\LaunchpadMacro.exe" --quit
ping -n 4 127.0.0.1 >nul
tasklist /fi "imagename eq LaunchpadMacro.exe" | find /i "LaunchpadMacro.exe" >nul && goto running

robocopy "%WORK%\dist\LaunchpadMacro" "%APP%" /mir /xf unins* /njh /njs /ndl /nfl /np
if errorlevel 8 goto failed
powershell -NoProfile -Command "$w = New-Object -ComObject WScript.Shell; foreach ($d in 'Desktop', 'Programs') { $s = $w.CreateShortcut((Join-Path ([Environment]::GetFolderPath($d)) 'Launchpad Macro.lnk')); $s.TargetPath = Join-Path $env:APP 'LaunchpadMacro.exe'; $s.WorkingDirectory = $env:APP; $s.Save() }" || goto failed

echo.
echo Done. Start Launchpad Macro from the desktop or the Start menu.
if not "%~1"=="/quiet" pause
exit /b 0

:running
echo Quit Launchpad Macro first (right-click its icon by the clock), then run this again.
if not "%~1"=="/quiet" pause
exit /b 1

:nopython
echo Building needs Python 3.11 or newer. Install it with this command, then run this again:
echo.
echo     winget install Python.Python.3.13
echo.
if not "%~1"=="/quiet" pause
exit /b 1

:failed
echo.
echo The build failed. The message above says why.
if not "%~1"=="/quiet" pause
exit /b 1
