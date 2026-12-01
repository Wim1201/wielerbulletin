@echo off
rem ============================================================================
rem  Wielerbulletin van de week - zaterdagochtend (Windows Taakplanner, 07:00)
rem
rem  1. zet de weekopdracht klaar (scripts\weekinfo.py -> logs\opdracht.md)
rem  2. laat Claude het script schrijven:  claude -p  < logs\opdracht.md
rem     (alleen zoeken op internet; schrijft in week\, nooit in episodes\)
rem  3. controleert het script en maakt op deze pc de mp3 met Piper
rem     (scripts\maak_audio_lokaal.py -> audio\week-<datum>.mp3), stem Nathalie
rem     (week- ervoor, zodat het niet botst met de dagaflevering audio\<datum>.mp3)
rem  4. zet de mp3 in iCloud Drive\Podcasts en stuurt een melding via ntfy (.ntfy_topic)
rem
rem  Staat los van GitHub (het weekbulletin blijft op de pc). Logboek: logs\zaterdag.log en logs\claude-<datum>.log
rem ============================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0.."
if not exist logs mkdir logs
set LOG=logs\zaterdag.log
set STEMMEN=%USERPROFILE%\week-in-commentaren\voices
for /f %%d in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmm"') do set STAMP=%%d
set CLOG=logs\claude-%STAMP%.log
echo.>>%LOG%
echo %date% %time%  start>>%LOG%

rem --- 1. weekopdracht --------------------------------------------------------
for /f "tokens=1,2" %%a in ('python scripts\weekinfo.py') do (set MODE=%%a& set EPID=%%b)
if not defined MODE (
  set REASON=weekinfo.py gaf geen uitvoer
  goto fail
)
echo %date% %time%  modus !MODE!, bulletin !EPID!>>%LOG%
if /i "!MODE!"=="CONTROLE" (
  if exist "audio\week-!EPID!.mp3" (
    echo %date% %time%  bulletin en mp3 bestaan al, niets te doen>>%LOG%
    exit /b 0
  )
  goto audio
)

rem --- 2. Claude --------------------------------------------------------------
del /q logs\laatste_run.txt 2>nul
call "%APPDATA%\npm\claude.cmd" -p --permission-mode acceptEdits ^
  --allowedTools "WebSearch" "WebFetch" "Read" "Write" "Edit" "Glob" "Grep" "Bash(python scripts/maak_audio_lokaal.py:*)" "Bash(python scripts\maak_audio_lokaal.py:*)" ^
  < logs\opdracht.md > %CLOG% 2>&1
set CL_EXIT=%errorlevel%
echo %date% %time%  claude klaar (exitcode %CL_EXIT%), zie %CLOG%>>%LOG%
if not "%CL_EXIT%"=="0" (
  set REASON=Claude stopte met exitcode %CL_EXIT%
  goto fail
)

rem --- 3. controleren en mp3 maken -------------------------------------------
:audio
python scripts\maak_audio_lokaal.py !EPID! --map week --controle >>%LOG% 2>&1
if errorlevel 1 (
  set REASON=het script in week\!EPID!.md ontbreekt of klopt niet
  goto fail
)
python scripts\maak_audio_lokaal.py !EPID! --map week --stem-a nl_BE-nathalie-medium --stemmen-map "%STEMMEN%" --titel "Het Wielerbulletin van de week staat klaar" --naam "Wielerbulletin van de week" --audio-naam week-!EPID! >>%LOG% 2>&1
if errorlevel 1 (
  set REASON=mp3 maken of melding sturen mislukt
  goto fail
)
echo %date% %time%  GESLAAGD: audio\week-!EPID!.mp3 gemaakt en melding verstuurd>>%LOG%
exit /b 0

:fail
echo %date% %time%  MISLUKT: !REASON!>>%LOG%
if exist .ntfy_topic (
  set /p TOPIC=<.ntfy_topic
  curl -s -H "Title: Wielerbulletin: run mislukt" -H "Tags: warning" -d "!REASON! (zie logs\zaterdag.log)" "https://ntfy.sh/!TOPIC!" >nul
)
exit /b 1
