# Slaat het Claude-token (uit 'claude setup-token') op als gebruikersvariabele CLAUDE_CODE_OAUTH_TOKEN.
# Het token verschijnt niet op het scherm en komt niet in de geschiedenis.
# Wat niet met sk-ant-oat01- begint, wordt geweigerd; de oude waarde blijft dan staan.
# Starten:  powershell -ExecutionPolicy Bypass -File "C:\Users\Wim\Documents\Wielerbulletin\scripts\token_opslaan.ps1"

$s = Read-Host "Plak het token (begint met sk-ant-oat01-) en druk op Enter" -AsSecureString
$b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
try {
    $t = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b)
}
$t = $t -replace '\s', ''

if ($t -notmatch '^sk-ant-oat01-[A-Za-z0-9_-]+$' -or $t.Length -lt 80) {
    $t = $null
    Write-Host "Dit is geen token: het moet beginnen met sk-ant-oat01-. Niets opgeslagen."
    exit 1
}

[Environment]::SetEnvironmentVariable('CLAUDE_CODE_OAUTH_TOKEN', $t, 'User')
$t = $null
Write-Host "Opgeslagen. Sluit dit venster en meld het aan Claude."
exit 0
