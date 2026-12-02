# Wielerbulletin

Elke ochtend om acht uur vijf minuten wielernieuws, voorgelezen als zakelijk nieuwsbulletin. Een PWA in geel en zwart die je via Safari op je iPhone-beginscherm zet: <https://wim1201.github.io/wielerbulletin/>.

## Huidige opzet (sinds 1 december 2026)

De dagelijkse aflevering loopt weer via GitHub, zoals vóór 28-11-2026, met één verschil: de audio wordt in de
GitHub Action gemaakt met de gratis computerstem **Piper** (Ronnie) in plaats van ElevenLabs. Voor de
dagelijkse aflevering zijn geen accounts, sleutels of secrets nodig, en het kost niets.

De **vrijdagspecial** (`*-vrijdagspecial.md`, `kind: special`) wordt vanaf vrijdag 4 december 2026 ingesproken
met de eigen gekloonde ElevenLabs-stem "Wim". Dat kost tegoed bij ElevenLabs (ongeveer 4.500 tot 5.000 tekens
per special) en vereist het secret `ELEVENLABS_API_KEY`. Is het tegoed te laag, dan valt de special terug op
Piper en krijg je een melding (zie *Stemkeuze*).

| Tijd | Wie | Wat |
|---|---|---|
| 07:45 (vrijdag ook 07:25) | Geplande Claude-taken | Zoeken het nieuws, schrijven `episodes\<datum>.md` (en op vrijdag `<datum>-vrijdagspecial.md`) in de map op Wims pc (`C:\Users\Wim\Documents\Wielerbulletin`). De pc moet aanstaan met de Claude-app open. |
| 07:30–09:00, elke 5 min | Taakplanner-taak "Wielerbulletin push" → `scripts\push_episodes.bat` | Commit nieuwe of gewijzigde bestanden in `episodes\` ("Aflevering via pc") en pusht ze naar `main`. Doet niets als er niets nieuws is. Maakt zelf geen audio. Logboek: `pc_push.log`. |
| direct na de push | GitHub Action `publish.yml` | Leest elk hoofdstuk voor met de stem uit `podcast.json` (dagelijks: Piper; special: ElevenLabs, stem "Wim"), voegt samen, berekent hoofdstuktijden en golfvorm, schrijft `feed.json`, bewaart de audio op de branch `audio`, publiceert naar GitHub Pages en stuurt een ntfy-melding. Duurt een paar minuten. |
| 08:00 | De app | Haalt `feed.json` op en zet het nieuwe bulletin klaar. |
| zaterdag 07:00 | Taakplanner-taak "Wielerbulletin van de week" → `scripts\zaterdag.bat` | Het weekbulletin. Blijft helemaal op de pc, zie verderop. |
| reserve | GitHub Action `write.yml` | Schrijft het dagelijkse script via de Anthropic API. Schema staat uit; alleen handmatig te starten (vereist secret `ANTHROPIC_API_KEY`). |

Belangrijk:

- **De map op de pc moet op de branch `main` staan.** `push_episodes.bat` pusht alleen vanaf `main`; staat de
  map op een andere branch, dan doet het niets en schrijft het "NIET OP MAIN" in `pc_push.log`.
- Zelf een script schrijven of corrigeren kan altijd: zet het bestand in `episodes\` en push (of wacht op de
  push-taak). Een gewijzigd script wordt opnieuw ingesproken; een ongewijzigd script wordt overgeslagen.
- De audio staat op de aparte branch `audio` (dagelijkse afleveringen 14 dagen, specials 56 dagen, telkens
  overschreven), zodat de repository niet dagelijks megabytes groeit.
- Staat een nieuwe aflevering in de app, dan stuurt de Action een **ntfy-melding** ("Het Wielerbulletin staat
  in de app", met de titel van de aflevering; tik erop om de app te openen). Het onderwerp is het secret
  `NTFY_TOPIC` (dezelfde waarde als in `.ntfy_topic`, dat niet in git staat). De melding komt alleen als er in
  die run een aflevering is ingesproken, of als je de run met de hand start; een push die alleen de app of een
  script wijzigt, geeft geen melding.
- Er komt **geen kopie in iCloud Drive** meer voor de dagelijkse aflevering; je luistert in de app. (Tussen
  28-11 en 01-12-2026 maakte de pc zelf een mp3 met melding; dat is gestopt.
  `scripts\audio_nieuwe_afleveringen.py` uit die periode wordt niet meer gebruikt.)
- Mislukt de run, dan stuurt GitHub een e-mail. De runs staan onder Actions → *Publiceer Wielerbulletin*.

### Stemkeuze

De stem staat in `podcast.json` in de hoofdmap (dezelfde opzet als bij De week in commentaren), nu per soort
aflevering:

```json
"engine": "piper",
"engine_per_kind": { "special": "elevenlabs" },
"piper": { "voice": "nl_NL-ronnie-medium", "tempo": 1.1, "sentence_pause": 0.4, "paragraph_pause": 0.4, "chapter_pause": 0.8 },
"elevenlabs": {
  "model": "eleven_v4",
  "voice_settings": { "stability": 0.5, "similarity_boost": 0.9 },
  "voices": { "A": { "name": "Wim", "id": "FtCf7mUsqtdPve1GUmYE" } },
  "credit_margin": 5000,
  "from_date": "2026-12-04"
}
```

- `engine` is de standaard (`"piper"` of `"elevenlabs"`). `engine_per_kind` is de uitzondering per soort
  aflevering: de soort is `kind` in de kop van het script (`special` bij de vrijdagspecial; zonder `kind` is
  het `dagelijks`). Alles op Piper: haal de regel `"special": "elevenlabs"` weg. Alles op ElevenLabs:
  `"engine": "elevenlabs"`.
- Pas `podcast.json` aan en push naar `main`. **Het geldt alleen voor nieuwe of gewijzigde afleveringen**; wat
  al is ingesproken blijft zoals het is.
- `from_date`: ElevenLabs geldt alleen voor afleveringen met een datum vanaf die dag. Een oudere special die je
  nog corrigeert, wordt dus met Piper opnieuw ingesproken en kost geen tegoed.

**Veiligheid bij ElevenLabs.** Vóór het inspreken vraagt `build_episodes.py` bij ElevenLabs op hoeveel tekens
er deze maand nog over zijn (dat kost niets). Is dat minder dan het aantal tekens van de aflevering plus
`credit_margin` (5.000), dan wordt de aflevering met Piper ingesproken en gewoon gepubliceerd, en krijg je de
ntfy-melding "ElevenLabs-tegoed bijna op, special met Piper ingesproken" (met het tegoed en wat er nodig was).
Hetzelfde gebeurt als het tegoed niet op te vragen is (sleutel ontbreekt of is ongeldig, ElevenLabs
onbereikbaar); de melding noemt dan de reden. Zo'n aflevering blijft daarna de Piper-opname: hij wordt niet
vanzelf opnieuw ingesproken als er weer tegoed is. Mislukt het inspreken zelf halverwege, dan mislukt de run
zoals voorheen (e-mail van GitHub).

Elke run zet bovendien het tegoed in het logboek van de stap "Maak audio" ("ElevenLabs-tegoed: nog … tekens
deze maand"), ook als er niets wordt ingesproken. Kan de sleutel het tegoed niet opvragen, dan staat er een
waarschuwing bij de run. Zelf controleren: Actions → *Publiceer Wielerbulletin* → *Run workflow*.

- `"piper"`: de instellingen staan eronder in `podcast.json`: `voice` (`nl_NL-ronnie-medium`, Ronnie, sinds
  01-12-2026; de afleveringen tot en met 01-12-2026 zijn ingesproken met `nl_BE-nathalie-medium`), `tempo`
  (1.1, hoger is rustiger), `sentence_pause` (0,4 s tussen zinnen), `paragraph_pause` (0,4 s tussen alinea's)
  en `chapter_pause` (0,8 s tussen hoofdstukken). Een andere Piper-stem: de naam is
  `<taal>-<naam>-<kwaliteit>` uit <https://huggingface.co/rhasspy/piper-voices>. De Action downloadt de stem
  één keer (ongeveer 60 MB) en bewaart hem in de Actions-cache.
- `"elevenlabs"`: stem (naam en `id`), `model` en `voice_settings` staan in `podcast.json` en gaan met elk
  verzoek mee; wat niet in `voice_settings` staat, blijft de standaard van ElevenLabs. Elk hoofdstuk gaat als
  één verzoek (bij meer dan 2.400 tekens in stukken) naar `text-to-speech`, het enige eindpunt dat naast
  `stability` ook `similarity_boost` aanneemt. Weigert dat eindpunt, dan probeert het script
  `text-to-dialogue` (alleen `stability`) en staat er een waarschuwing bij de run. Alleen de sleutel is een
  secret: `ELEVENLABS_API_KEY`. Het secret `ELEVENLABS_VOICE_ID` wordt niet meer gebruikt.

Controleren zonder tegoed te gebruiken:

```
python scripts\build_episodes.py --dry-run
python scripts\build_episodes.py --dry-run --credit 3000
```

`--dry-run` toont per nieuwe aflevering welke stem hij krijgt en, bij ElevenLabs, elk verzoek (adres met de
stem, model, `voice_settings`, aantal tekens). Er wordt niets ingesproken, verstuurd of bewaard. Met
`--credit N` doet het script alsof er nog N tekens tegoed zijn, zodat je de terugval naar Piper ziet. Zonder
`--credit` en zonder sleutel op de pc slaat de droge run de tegoedcontrole over.

Proefopnamen om stemmen te vergelijken (eerste twee alinea's van een aflevering, tempo 1.1, 0,4 s stilte
tussen zinnen) staan in `audio\proef\` en zijn gemaakt met:

```
python scripts\proef_stemmen.py 2026-12-01
```

### Tekens als č, á en é

Alle tekst wordt als UTF-8 gelezen en weggeschreven (`feed.json`, de hoofdstukgegevens, de uitvoer in het
logboek), zodat namen als Pogačar en Tábor goed blijven. In `push_episodes.bat` staat daarom
`set PYTHONIOENCODING=utf-8`, in `publish.yml` `PYTHONUTF8: "1"`.

### Getest op 02-12-2026 (special naar de stem "Wim", tegoedcontrole)

Alles op de pc, zonder tegoed te gebruiken; er is niets opnieuw ingesproken en niets naar GitHub gepusht.

- `build_episodes.py --show-engine` (de stap waarmee de Action de stem leest) geeft `engine=piper`,
  `voice=nl_NL-ronnie-medium`, `elevenlabs=true`, `kind_special=elevenlabs`, `elevenlabs_voice=Wim`,
  `model=eleven_v4`, `stability=0.5` en `similarity_boost=0.9`.
- Droog, met elke netwerkverbinding geblokkeerd, met een kopie van de audio-branch als opslag en twee
  proefbestanden voor 4 december (`--dry-run --credit 40000 --today 2026-12-04`): de dagaflevering gaat naar
  Piper (`nl_NL-ronnie-medium`), de special naar ElevenLabs: negen verzoeken (4.651 tekens), alle naar
  `text-to-speech/FtCf7mUsqtdPve1GUmYE` met `"model_id": "eleven_v4"` en
  `"voice_settings": {"stability": 0.5, "similarity_boost": 0.9}`. De negen bestaande afleveringen in het
  venster zijn "up to date".
- Terugval: met `--credit 6000` en `--credit 9650` gaat de special naar Piper met de melding
  "ElevenLabs-tegoed bijna op, special met Piper ingesproken (nog 6.000 tekens, nodig 4.651 plus 5.000
  reserve)"; met `--credit 9651` (precies genoeg) gaat hij naar ElevenLabs.
- Volledige run met een nagemaakt ElevenLabs en ntfy (geen internet) en echte Piper: bij 40.000 tekens tegoed
  vraagt het script eerst het tegoed op en stuurt dan negen spraakverzoeken met de stem "Wim" en de
  instellingen hierboven; de dagaflevering wordt door Ronnie ingesproken (6:04). Bij 6.000 tekens gaat er
  geen enkel spraakverzoek naar ElevenLabs, spreekt Ronnie de special in (5:44), staat hij in `feed.json` en
  gaat de melding naar ntfy. Een tweede run op dezelfde opslag spreekt niets opnieuw in.
- Zonder sleutel: de special gaat naar Piper met de melding "ElevenLabs-tegoed niet op te vragen (het secret
  ELEVENLABS_API_KEY ontbreekt), special met Piper ingesproken".
- Een gewijzigde special van vóór 4 december gaat naar Piper (`from_date`), niet naar ElevenLabs.
- De huidige afleveringen met een kopie van de audio-branch: alle tien "up to date", geen enkel verzoek naar
  ElevenLabs. De eerstvolgende push spreekt dus niets opnieuw in.
- Op GitHub, na de push (run 46886507051) en met een handmatige run (46886816650): beide geslaagd, alle tien
  afleveringen "up to date", niets ingesproken. **De sleutel in het secret `ELEVENLABS_API_KEY` (van
  09-10-2026) is geldig, maar mag het tegoed niet opvragen**: ElevenLabs antwoordt met HTTP 401, "missing the
  permission user_read", en bij de run staat de waarschuwing "ElevenLabs-tegoed niet op te vragen". Zolang
  dat zo is, gaat elke special naar Piper, met een melding. Oplossing: geef de sleutel bij ElevenLabs
  (Developers → API Keys) leesrecht op *User*, of zet de sleutel van De week in commentaren (die het tegoed
  wel kan opvragen) in dit secret met `gh secret set ELEVENLABS_API_KEY`. Daarna een handmatige run: in de
  stap "Maak audio" moet dan "ElevenLabs-tegoed: nog … tekens deze maand" staan.
- Opgelost op 02-12-2026: de sleutel heeft bij ElevenLabs leesrecht op *User* gekregen (het secret zelf is
  niet gewijzigd). Handmatige run 46889656463: geslaagd, "ElevenLabs-tegoed: nog 77.117 tekens deze maand",
  geen waarschuwing, alle tien afleveringen "up to date", niets ingesproken.
- Nog niet in het echt gezien: een special met de stem "Wim" in de Action (eerste keer: vrijdag 4 december
  2026) en de melding bij een echte terugval.

### Getest op 01-12-2026

- `publish.yml` na de push van 12:02 (run 46632483633): geslaagd, hele run 2 minuten (audio maken 1 minuut); 29-11, 30-11
  en 01-12 ingesproken met Piper, oudere afleveringen overgeslagen ("up to date"), 9 afleveringen in `feed.json`.
- De app toont "Vandaag, 1 december" met audio van 5:14, negen hoofdstukken met tijden en de golfvorm;
  Pogačar en Tábor staan er goed in.
- `push_episodes.bat` zonder nieuwe bestanden: doet niets, `pc_push.log` blijft ongewijzigd.
- Nog niet in het echt gezien: de eerste automatische push door de Taakplanner (2 december, vanaf 07:30).

Na de overstap op `podcast.json` (zelfde dag):

- Run na de push (46649139898) en handmatige run (46649343507): beide geslaagd in ongeveer 45 seconden,
  stap "Maak audio (piper)", alle 9 afleveringen "up to date", niets opnieuw ingesproken; de mp3's op de
  branch `audio` zijn ongewijzigd.
- Melding: bij de push-run "Geen nieuwe aflevering, geen melding", bij de handmatige run "Melding verstuurd"
  en aangekomen bij ntfy ("Het Wielerbulletin staat in de app").
- ElevenLabs alleen droog getest, op de pc en zonder tegoed: met `"engine": "elevenlabs"` slaat de Action de
  twee Piper-stappen over en draait "Maak audio (elevenlabs)" met `eleven_v4`; zonder de secrets stopt het
  script met een foutmelding (exitcode 1). Een echte aflevering met ElevenLabs is niet gemaakt.
- Nog niet in het echt gezien: de melding bij een nieuwe aflevering na een gewone push (2 december).

## Het weekbulletin op zaterdag (op de pc, ongewijzigd)

Geen GitHub. `scripts\zaterdag.bat` (Taakplanner, zaterdag 07:00): `weekinfo.py` zet `logs\opdracht.md` klaar,
`claude -p` schrijft `week\<zaterdag>.md` (opdracht: `prompts\weekbulletin.md`), `maak_audio_lokaal.py`
controleert het en maakt op de pc met Piper `audio\week-<zaterdag>.mp3` plus `-telefoon.mp3`, zet de mp3 als
"Wielerbulletin van de week <datum>.mp3" in iCloud Drive\Podcasts en stuurt een melding via ntfy (onderwerp in
`.ntfy_topic`, hetzelfde als bij De week in commentaren). Bij een fout: ntfy-melding "run mislukt".
De stemmen komen uit `C:\Users\Wim\week-in-commentaren\voices`. Claude draait op het Claude-abonnement
(geen API-sleutel).

Let op: het weekbulletin schrijft in `week\`, nooit in `episodes\`. Alles in `episodes\` gaat naar GitHub en
komt in de app.

Logboeken: `logs\zaterdag.log` (kort), `logs\claude-<datum_tijd>.log` (uitvoer van Claude).

Het weekbulletin heet `week-<datum>` (optie `--audio-naam` van `maak_audio_lokaal.py`), zodat het niet botst
met een dagaflevering van dezelfde zaterdag.

Aanmelden van Claude in de geplande runs: gebruikersvariabele `CLAUDE_CODE_OAUTH_TOKEN` (token van het
abonnement, gemaakt met `claude setup-token` op 29-11-2026, ongeveer een jaar geldig: vernieuwen vóór eind
november 2027). Zonder deze variabele verliep de gewone aanmelding en mislukten de runs van 21-11 en 28-11 om
07:00 ("OAuth session expired"). Vernieuwen: `claude setup-token`, token kopiëren, dan
`powershell -ExecutionPolicy Bypass -File scripts\token_opslaan.ps1` (weigert alles wat niet met
`sk-ant-oat01-` begint). Per ongeluk als opdracht geplakt? Dan `scripts\token_uit_geschiedenis.ps1`: zet het
token uit de PowerShell-geschiedenis in de variabele en wist het daar.

## Taakplanner (eenmalig instellen)

Open de **Opdrachtprompt** (niet Git Bash).

De push-taak (bestaat al en hoeft niet opnieuw; de taak roept nog steeds `push_episodes.bat` aan):

```
schtasks /Create /TN "Wielerbulletin push" /TR "C:\Users\Wim\Documents\Wielerbulletin\scripts\push_episodes.bat" /SC DAILY /ST 07:30 /RI 5 /DU 01:30 /F
```

Het weekbulletin:

```
schtasks /Create /TN "Wielerbulletin van de week" /XML "C:\Users\Wim\Documents\Wielerbulletin\scripts\taakplanner-zaterdag.xml" /F
```

Proef: `schtasks /Run /TN "<naam>"` en daarna het logboek bekijken (staat er niets nieuws in `episodes\`, dan
blijft `pc_push.log` leeg).

## GitHub (eenmalig instellen)

1. **Repository**: `Wim1201/wielerbulletin`, publiek (GitHub Pages is gratis voor publieke repo's).
2. **Pages**: Settings → Pages → *Build and deployment* → Source: **GitHub Actions**.
3. **Secrets** (Settings → Secrets and variables → Actions): `NTFY_TOPIC` voor de meldingen (staat erin sinds
   01-12-2026) en `ELEVENLABS_API_KEY` voor de vrijdagspecial (staat erin sinds 09-10-2026). De sleutel moet
   ook het tegoed mogen opvragen (bij een sleutel met beperkte rechten: leesrecht op *User*); anders gaat
   elke special naar Piper, met een melding. Een nieuwe sleutel zetten: `gh secret set ELEVENLABS_API_KEY`
   vanuit deze map (vraagt de sleutel, toont hem niet). De Action krijgt de sleutel alleen mee als
   `podcast.json` ergens `"elevenlabs"` kiest. Het secret `ELEVENLABS_VOICE_ID` en de variable
   `ELEVENLABS_MODEL` worden niet meer gebruikt: stem en model staan in `podcast.json`.
   `ANTHROPIC_API_KEY` is alleen nodig als je `write.yml` wilt gebruiken.
4. **Handmatig publiceren**: Actions → *Publiceer Wielerbulletin* → *Run workflow*.
5. **Op de iPhone**: open de link bovenaan in Safari → Deel-knop → *Zet op beginscherm*.

GitHub start geplande runs soms 5 tot 20 minuten later dan de cron-tijd; dat geldt alleen voor `write.yml`
(schema staat uit). `publish.yml` start direct bij een push.

## Kosten

De dagelijkse aflevering kost niets: Piper draait in de GitHub Action (gratis voor publieke repo's) en heeft
geen tegoed of abonnement. De vrijdagspecial kost ElevenLabs-tegoed: ongeveer 4.500 tot 5.000 tekens per
special, dus rond 20.000 tot 25.000 per maand, naast de ongeveer 45.000 van De week in commentaren. Op
02-12-2026 was er van de 110.153 tekens per maand nog 77.117 over. Door de tegoedcontrole gaat een special
nooit over het tegoed heen: bij minder dan de aflevering plus 5.000 tekens wordt het Piper.

## Lokaal testen

```bash
pip install -r scripts/requirements.txt   # plus ffmpeg
python scripts/build_episodes.py --episodes episodes --store store --voices "%USERPROFILE%\week-in-commentaren\voices"
python scripts/build_episodes.py --episodes episodes --store store --fake-tts   # zonder Piper: alleen een toon
python scripts/build_episodes.py --dry-run                                      # toont de stemkeuze, maakt niets
```

Let op: de eerste regel spreekt een nieuwe special echt in bij ElevenLabs als de sleutel in
`ELEVENLABS_API_KEY` staat; zonder sleutel wordt het Piper.

Het resultaat staat in `store\` (staat in `.gitignore`): `store\audio\<id>.mp3`, `<id>.json` en `store\feed.json`.

## Bestanden

| Pad | Inhoud |
|---|---|
| `app/` | De PWA: `index.html`, `app.css`, `app.js`, `sw.js`, manifest en iconen |
| `episodes/` | Eén script per dag (`<datum>.md`) plus op vrijdag de special (`<datum>-vrijdagspecial.md`); `## `-koppen worden hoofdstukken, `### `-koppen subhoofdstukken |
| `podcast.json` | Titel, beschrijving en de stemkeuze: `engine`, `engine_per_kind` plus de instellingen voor Piper en ElevenLabs |
| `scripts/build_episodes.py` | Tekst → audio (stem per soort aflevering uit `podcast.json`, met tegoedcontrole voor ElevenLabs) → `feed.json`; draait in `publish.yml` |
| `scripts/maak_audio_lokaal.py` | Piper op de pc voor het weekbulletin; de Piper-code (stem laden en downloaden, voorlezen) wordt ook door `build_episodes.py` en `proef_stemmen.py` gebruikt |
| `scripts/proef_stemmen.py` | Maakt proefopnamen met verschillende Piper-stemmen in `audio\proef\` |
| `scripts/push_episodes.bat` | Commit en pusht nieuwe afleveringen (Taakplanner) |
| `scripts/zaterdag.bat` | Het weekbulletin op zaterdag (Taakplanner) |
| `scripts/write_episode.py` | Nieuws zoeken en script schrijven via de Anthropic API (reserve); controleert het formaat en probeert één keer opnieuw |
| `prompts/` | De opdrachten voor het dagelijkse bulletin, de vrijdagspecial en het weekbulletin; hier pas je inhoud en bronnen aan |
| `.github/workflows/publish.yml` | Maakt de audio, publiceert en stuurt de melding bij elke push naar `main` (in `episodes/`, `app/`, `scripts/`, `podcast.json` of de workflows) |
| `.github/workflows/write.yml` | Reserve: schrijft het script en roept daarna `publish.yml` aan; alleen handmatig |

## Geschiedenis

- 09-10-2026: eerste opzet, audio met ElevenLabs in `publish.yml` (zie `docs\wielerbulletin_verslag_opzet_09-10-2026.md`).
- 28-11-2026: alles naar de pc, audio met Piper, melding via ntfy; geen push naar GitHub meer.
- 01-12-2026: terug naar GitHub en de app; audio met Piper in de Action. De afleveringen van 29-11, 30-11 en
  01-12 zijn alsnog gepusht.
- 01-12-2026: podcaststandaard zoals De week in commentaren: stemkeuze in `podcast.json` (`engine`), de
  ElevenLabs-route terug als keuze, ntfy-melding aan het eind van de run.
- 02-12-2026: stemkeuze per soort aflevering (`engine_per_kind`): de vrijdagspecial gaat vanaf 4 december naar
  de eigen ElevenLabs-stem "Wim" (`eleven_v4`, stability 0,5, similarity_boost 0,9; de stem staat in
  `podcast.json` in plaats van in een secret), de dagelijkse aflevering blijft op Piper. Tegoedcontrole vóór
  het inspreken, met terugval naar Piper en een ntfy-melding. `build_episodes.py` kreeg `--dry-run` en
  `--credit`.
