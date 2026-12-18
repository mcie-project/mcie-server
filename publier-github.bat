@echo off
rem MCIE Server pour Debian 13 : publication sur GitHub (mcie-project/mcie-server) avec Git seulement.
rem Double-cliquez : le zip MCIE-Server-...-depot-github-final.zip OU le dossier mcie-server doit etre dans ce dossier (ou glissez-le sur ce fichier).
chcp 65001 >nul
cd /d "%~dp0"
set "BASH="
if exist "%ProgramFiles%\Git\bin\bash.exe" set "BASH=%ProgramFiles%\Git\bin\bash.exe"
if not defined BASH if exist "%ProgramFiles(x86)%\Git\bin\bash.exe" set "BASH=%ProgramFiles(x86)%\Git\bin\bash.exe"
if not defined BASH if exist "%LocalAppData%\Programs\Git\bin\bash.exe" set "BASH=%LocalAppData%\Programs\Git\bin\bash.exe"
if not defined BASH for /f "delims=" %%G in ('where git 2^>nul') do if exist "%%~dpG..\bin\bash.exe" set "BASH=%%~dpG..\bin\bash.exe"
if not defined BASH (
  echo Git Bash introuvable. Installez Git pour Windows : https://git-scm.com/download/win
  pause
  exit /b 1
)
echo Git Bash : %BASH%
if "%~1"=="" ("%BASH%" "%~dp0publier-github.sh") else ("%BASH%" "%~dp0publier-github.sh" "%~1")
echo.
pause
