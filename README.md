# Wielerbulletin

Elke ochtend om acht uur vijf minuten wielernieuws, voorgelezen als zakelijk nieuwsbulletin. Een PWA in geel en zwart die je via Safari op je iPhone-beginscherm zet.

## Huidige opzet (sinds 28 november 2026): alles op de pc

Geen GitHub en geen ElevenLabs. Audio met de gratis computerstem Piper (Nathalie, `nl_BE-nathalie-medium`),
meldingen via ntfy (onderwerp in `.ntfy_topic`, hetzelfde als bij De week in commentaren). De stemmen komen
uit `C:\Users\Wim\week-in-commentaren\voices`. Claude draait op het Claude-abonnement (geen API-sleutel).

| Wanneer | Taakplanner-taak → script | Wat |
|---|---|---|
| zaterdag 07:00 | "Wielerbulletin van de week" → `scripts\zaterdag.bat` | `weekinfo.py` zet `logs\opdracht.md` klaar, `claude -p` schrijft `week\<zaterdag>.md` (opdracht: `prompts\weekbulletin.md`), `maak_audio_lokaal.py` controleert het en maakt `audio\week-<zaterdag>.mp3` plus `-telefoon.mp3`, zet de mp3 als "Wielerbulletin van de week <datum>.mp3" in iCloud Drive\Podcasts en stuurt een melding. Bij een fout: ntfy-melding "run mislukt". |
| elke 5 min, 07:30–09:00 | "Wielerbulletin push" → `scripts\push_episodes.bat` | `audio_nieuwe_afleveringen.py` maakt een mp3 van elk nieuw bestand in `episodes\` (jonger dan 36 uur, nog geen mp3, geen `.mislukt`) en stuurt een melding. Doet niets als er niets nieuws is. Geen git meer. |

De dagelijkse scripts in `episodes\` komen van geplande Claude-taken buiten deze map.

Logboeken: `logs\zaterdag.log` (kort), `logs\claude-<datum_tijd>.log` (uitvoer van Claude), `pc_push.log` (push-taak).
Opnieuw proberen na een mislukte aflevering: verwijder `audio\<id>.mislukt`.

Het weekbulletin heet `week-<datum>` (optie `--audio-naam` van `maak_audio_lokaal.py`), zodat het niet botst met
de dagaflevering van dezelfde zaterdag (`audio\<datum>.mp3`, in iCloud "Wielerbulletin <datum>.mp3").

Getest op 28-11-2026:
- zaterdag-run handmatig gestart om 15:10: GESLAAGD (`week\2026-11-28.md`, mp3 nu `audio\week-2026-11-28.mp3`);
- `zaterdag.bat` opnieuw (controlemodus): ziet `audio\week-2026-11-28.mp3` en doet niets;
- `--audio-naam` met het weekbulletin: mp3 onder de nieuwe naam gemaakt;
- `push_episodes.bat`: maakte `audio\2026-11-28.mp3` van `episodes\2026-11-28.md` en stuurde de melding; tweede run deed niets.

Aanmelden van Claude in de geplande runs: gebruikersvariabele `CLAUDE_CODE_OAUTH_TOKEN` (token van het abonnement,
gemaakt met `claude setup-token` op 29-11-2026, ongeveer een jaar geldig: vernieuwen vóór eind november 2027).
Zonder deze variabele verliep de gewone aanmelding en mislukten de runs van 21-11 en 28-11 om 07:00 ("OAuth session expired").
Vernieuwen: `claude setup-token`, token kopiëren, dan `powershell -ExecutionPolicy Bypass -File scripts\token_opslaan.ps1`
(weigert alles wat niet met `sk-ant-oat01-` begint). Per ongeluk als opdracht geplakt? Dan `scripts\token_uit_geschiedenis.ps1`:
zet het token uit de PowerShell-geschiedenis in de variabele en wist het daar. Getest op 29-11-2026: `claude -p` werkt met het token.

Taken (opnieuw) registreren, in de Opdrachtprompt:
`schtasks /Create /TN "Wielerbulletin van de week" /XML "C:\Users\Wim\Documents\Wielerbulletin\scripts\taakplanner-zaterdag.xml" /F`
(de push-taak: zie "Pc-push instellen" hieronder). Proef: `schtasks /Run /TN "<naam>"` en daarna het logboek bekijken.

## Hoe het werkt (oorspronkelijke opzet, dagelijks; niet meer in gebruik)

| Tijd | Wie | Wat |
|---|---|---|
| 07:45 (vrijdag ook 07:25) | Geplande Claude-taken | Zoeken het nieuws, schrijven `episodes/<datum>.md` (en op vrijdag `<datum>-vrijdagspecial.md`) en zetten het bestand in de map op Wims pc (`C:\Users\Wim\Documents\Wielerbulletin`, "Werk in een map"). Pc moet aanstaan met de Claude-app open. |
| 07:30–09:00, elke 5 min | Windows Taakplanner → `scripts/push_episodes.bat` | (Tot 28-11-2026) commit en pusht nieuwe bestanden in `episodes/`. Logboek: `pc_push.log`. |
| reserve | GitHub Action `write.yml` | Schrijft hetzelfde via de Anthropic API. Schema staat uit; alleen handmatig te starten (vereist secret `ANTHROPIC_API_KEY`). |
| ± 07:50 | `publish.yml` (bij elke push, of aangeroepen door `write.yml`) | Spreekt elk hoofdstuk in met ElevenLabs (`eleven_v4`), voegt samen, berekent hoofdstuktijden en golfvorm, schrijft `feed.json` en publiceert naar GitHub Pages |
| 08:00 | De app | Haalt `feed.json` op en zet het nieuwe bulletin klaar |

De ElevenLabs- en Anthropic-sleutels staan alleen als secret in GitHub.

GitHub start geplande runs soms 5 tot 20 minuten later dan de cron-tijd. In de wintertijd draait `write.yml` een uur eerder (06:35), omdat de cron-tijd in UTC staat.

Zelf een script schrijven of corrigeren kan altijd: zet het bestand in `episodes/` en push. Bestaat het bestand van vandaag al, dan slaat `write.yml` het over. De audio staat op de aparte branch `audio` (alleen de laatste 14 dagen, telkens overschreven), zodat de repository niet dagelijks megabytes groeit.

## Eenmalig instellen

1. **Repository aanmaken** op GitHub: `Wim1201/wielerbulletin`. Publiek is het eenvoudigst (GitHub Pages is gratis voor publieke repo's; voor een privé-repo met Pages heb je GitHub Pro nodig).
2. **Bestanden pushen** (Git Bash):
   ```bash
   cd ~/wielerbulletin
   git init -b main
   git add README.md app scripts episodes .github .gitignore docs/wielerbulletin_verslag_opzet_09-10-2026.md
   git status --short | grep -E "^A"
   git commit -m "Wielerbulletin: app, pijplijn en eerste aflevering"
   git remote add origin https://github.com/Wim1201/wielerbulletin.git
   git push -u origin main
   ```
3. **Secrets** in GitHub → Settings → Secrets and variables → Actions → *New repository secret*:
   - `ELEVENLABS_API_KEY` — je API-sleutel van elevenlabs.io (Profile → API keys). Geef de sleutel minimaal *Text to Speech*-rechten.
   - `ELEVENLABS_VOICE_ID` — het id van een Nederlandse stem (Voices → stem kiezen → *Copy voice ID*). Kies een rustige, zakelijke nieuwslezersstem.
   - Optioneel als *variable* (niet secret): `ELEVENLABS_MODEL`, standaard `eleven_v4`.
4. **Pages aanzetten**: Settings → Pages → *Build and deployment* → Source: **GitHub Actions**.
5. **Eerste run**: Actions → *Publiceer Wielerbulletin* → *Run workflow*. Na een paar minuten staat de app op `https://wim1201.github.io/wielerbulletin/`.
6. **Op de iPhone**: open die link in Safari → Deel-knop → *Zet op beginscherm*.
7. **Claude-toegang tot de repo**: de geplande taak moet kunnen pushen. Controleer dat de Claude GitHub-app toegang heeft tot `wielerbulletin` (claude.ai → Instellingen → Connectors → GitHub). De taak meldt het als dat niet lukt.

## Pc-push instellen (eenmalig)

Open de **Opdrachtprompt** (niet Git Bash) en voer uit:

```
schtasks /Create /TN "Wielerbulletin push" /TR "C:\Users\Wim\Documents\Wielerbulletin\scripts\push_episodes.bat" /SC DAILY /ST 07:30 /RI 5 /DU 01:30 /F
```

Testen: `schtasks /Run /TN "Wielerbulletin push"` en daarna `pc_push.log` bekijken (staat er niets nieuws, dan blijft het logboek leeg).
De secties hieronder (kosten, ElevenLabs) horen bij de oorspronkelijke opzet.

## Kosten

Vijf minuten is ongeveer 4.000–4.500 tekens per dag, dus zo'n 130.000 tekens per maand. Controleer het tegoed van je ElevenLabs-abonnement; v4 verbruikt credits per teken.

## Lokaal testen zonder ElevenLabs

```bash
pip install -r scripts/requirements.txt   # plus ffmpeg
python scripts/build_episodes.py --episodes episodes --store store --fake-tts
```

## Bestanden

| Pad | Inhoud |
|---|---|
| `app/` | De PWA: `index.html`, `app.css`, `app.js`, `sw.js`, manifest en iconen |
| `episodes/` | Eén script per dag (`<datum>.md`) plus op vrijdag de special (`<datum>-vrijdagspecial.md`); `## `-koppen worden hoofdstukken, `### `-koppen subhoofdstukken |
| `scripts/build_episodes.py` | Tekst → audio → `feed.json` |
| `scripts/write_episode.py` | Nieuws zoeken en script schrijven via de Anthropic API; controleert het formaat en probeert één keer opnieuw |
| `prompts/` | De opdracht voor het dagelijkse bulletin en de vrijdagspecial; hier pas je inhoud en bronnen aan |
| `.github/workflows/write.yml` | Schrijft elke ochtend het script en roept daarna `publish.yml` aan; handmatig te starten met keuze dagelijks, vrijdagspecial, beide of test |
| `.github/workflows/publish.yml` | Bouwt en publiceert bij elke push |
