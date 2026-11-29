@echo off
setlocal
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo .NET Framework C# compiler was not found.
  echo Install .NET Framework 4.x Developer Pack or Build Tools, then try again.
  pause
  exit /b 1
)
if not exist "%~dp0FaEnKeyFix.Native.cs" (
  echo ERROR: FaEnKeyFix.Native.cs is missing.
  echo Extract ALL files from this package into the same folder.
  pause
  exit /b 1
)
"%CSC%" /nologo /target:exe /platform:anycpu /optimize+ /out:"%~dp0FaEnKeyFix.Native.exe" /reference:System.Windows.Forms.dll "%~dp0FaEnKeyFix.Native.cs"
if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)
echo.
echo Build successful: FaEnKeyFix.Native.exe
echo Keep this EXE beside faen_keyfix_integrated.py.
pause
