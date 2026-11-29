# Haalt een per ongeluk als opdracht geplakt Claude-token (sk-ant-oat01-...) uit de PowerShell-geschiedenis,
# slaat het op als gebruikersvariabele CLAUDE_CODE_OAUTH_TOKEN en wist daarna elke regel met 'sk-ant-'
# uit de geschiedenis. Het token verschijnt nergens op het scherm.
# Starten:  powershell -ExecutionPolicy Bypass -File "C:\Users\Wim\Documents\Wielerbulletin\scripts\token_uit_geschiedenis.ps1"

$f = Join-Path $env:APPDATA 'Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt'
if (-not (Test-Path $f)) { Write-Host "Geen geschiedenisbestand gevonden. Niets gewijzigd."; exit 1 }

$regels = [IO.File]::ReadAllLines($f)
$treffers = @($regels | Where-Object { $_ -match 'sk-ant-oat01-[A-Za-z0-9_-]{60,}' })
if ($treffers.Count -ne 1) {
    Write-Host "Verwacht precies 1 regel met een token, gevonden: $($treffers.Count). Niets gewijzigd."
    exit 1
}

$t = [regex]::Match($treffers[0], 'sk-ant-oat01-[A-Za-z0-9_-]+').Value
$treffers = $null
[Environment]::SetEnvironmentVariable('CLAUDE_CODE_OAUTH_TOKEN', $t, 'User')
$t = $null

$schoon = @($regels | Where-Object { $_ -notmatch 'sk-ant-' })
$regels = $null
[IO.File]::WriteAllLines($f, [string[]]$schoon, (New-Object Text.UTF8Encoding $false))

Write-Host "Token opgeslagen en uit de geschiedenis gewist. Sluit dit venster en meld het aan Claude."
exit 0
