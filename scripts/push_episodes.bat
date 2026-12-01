@echo off
rem Wielerbulletin: pusht nieuwe afleveringen die de geplande Claude-taak in episodes\ heeft gezet.
rem GitHub (publish.yml) maakt daarna de audio met Piper en zet de aflevering in de app.
rem Op deze pc wordt geen audio meer gemaakt.
rem Draait via Windows Taakplanner elke 5 minuten tussen 07:30 en 09:00. Doet niets als er niets nieuws is.
rem Logboek: pc_push.log in de hoofdmap van de repo.
setlocal
cd /d "%~dp0.."
rem Uitvoer van Python als UTF-8, anders loopt het vast op tekens als de c-hacek in Pogacar.
set PYTHONIOENCODING=utf-8
set LOG=pc_push.log

rem 0. Alleen pushen vanaf main: op een andere branch zou de aflevering nooit op GitHub komen.
set BRANCH=
for /f %%b in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set BRANCH=%%b
if /i not "%BRANCH%"=="main" (
  echo %date% %time%  NIET OP MAIN, branch is "%BRANCH%": niets gedaan>>%LOG%
  exit /b 1
)

rem 1. Nieuwe of gewijzigde afleveringen committen (alleen episodes\*.md)
rem (geen findstr-regex met $: die werkt niet op de LF-uitvoer van git)
git status --porcelain -- episodes | findstr /i /c:".md" >nul
if not errorlevel 1 (
  echo %date% %time%  nieuwe aflevering gevonden>>%LOG%
  git add -- "episodes/*.md" >>%LOG% 2>&1
  git commit -q -m "Aflevering via pc" >>%LOG% 2>&1
)

rem 2. Niets te pushen? Dan klaar.
set AHEAD=0
for /f %%n in ('git rev-list --count origin/main..HEAD 2^>nul') do set AHEAD=%%n
if "%AHEAD%"=="0" exit /b 0

rem 3. Pushen, maximaal drie pogingen
for /l %%i in (1,1,3) do (
  git pull -q --rebase --autostash origin main >>%LOG% 2>&1
  git push -q origin main >>%LOG% 2>&1 && goto ok
  timeout /t 20 /nobreak >nul
)
echo %date% %time%  PUSH MISLUKT>>%LOG%
exit /b 1

:ok
echo %date% %time%  push gelukt>>%LOG%
exit /b 0
