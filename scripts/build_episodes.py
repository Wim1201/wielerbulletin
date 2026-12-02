#!/usr/bin/env python3
"""
Build the Wielerbulletin feed.

For every script in episodes/*.md (last KEEP_DAYS days) this:
  1. splits the script into chapters (## headings),
  2. renders each chapter to speech. Which voice: "engine" in podcast.json is the
     default, "engine_per_kind" overrides it per kind of episode (front matter
     "kind", e.g. {"special": "elevenlabs"} for the Friday special).
       "piper"       free offline voice (pip package piper-tts), runs inside the
                     GitHub Action; no accounts or secrets. Voice, tempo and pauses
                     are under "piper". The Piper code is shared with
                     maak_audio_lokaal.py; the voice is downloaded once from
                     Hugging Face into --voices (the workflow caches that folder).
       "elevenlabs"  ElevenLabs; voice (name and id), model and voice_settings
                     (stability, similarity_boost) are under "elevenlabs" and go with
                     every request. Needs the secret ELEVENLABS_API_KEY.
     Safety for ElevenLabs: before an episode is rendered the script asks how many
     characters are left this month (costs nothing). If that is less than the
     episode plus "credit_margin" (5000), or it cannot be asked, the episode is
     rendered with Piper, published as usual, and a ntfy notification is sent.
     Episodes dated before "elevenlabs" > "from_date" always go to Piper.
  3. joins the chapters into one mp3 with a short pause in between,
  4. stores chapter start times and a waveform envelope for the app,
  5. writes feed.json and removes audio older than KEEP_DAYS.

Already rendered episodes are skipped (keyed on a hash of the script), so a
re-run only renders what is new, and another engine or voice only applies to
new or changed episodes.

Usage:
  python scripts/build_episodes.py --episodes episodes --store store
  python scripts/build_episodes.py ... --fake-tts     # test without any voice
  python scripts/build_episodes.py --show-engine      # prints engine=..., voice=..., elevenlabs=...
  python scripts/build_episodes.py --dry-run          # shows which voice each new episode gets and
                                                      # every ElevenLabs request; sends and writes nothing
  python scripts/build_episodes.py --dry-run --credit 3000   # same, pretending 3000 characters are left
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ENGINES = ("piper", "elevenlabs")
API_BASE = "https://api.elevenlabs.io/v1"
# Fallbacks only: the values in podcast.json ("piper" and "elevenlabs") win.
DEFAULT_VOICE = "nl_NL-ronnie-medium"
PIPER_TEMPO = 1.1           # Piper length_scale: >1 is a little calmer
SENTENCE_PAUSE = 0.4        # seconds of silence between two sentences
PARAGRAPH_PAUSE = 0.4       # seconds of silence between two paragraphs
DEFAULT_MODEL = "eleven_v4"
ELEVEN_CHUNK = 2400         # max. characters per ElevenLabs request (whole paragraphs)
ELEVEN_CHUNK_PAUSE = 0.3    # seconds of silence between two requests of one chapter
CREDIT_MARGIN = 5000        # characters that must stay left after an ElevenLabs episode
KEEP_DAYS = int(os.environ.get("KEEP_DAYS", "14"))
# Specials (e.g. the weekly Friday special) are kept longer than the daily bulletin.
KEEP_DAYS_SPECIAL = int(os.environ.get("KEEP_DAYS_SPECIAL", "56"))
PAUSE_SECONDS = 0.8         # seconds of silence between two chapters
PEAK_COUNT = 240
SAMPLE_RATE = 44100


def annotate(message: str) -> None:
    """Print an error; on GitHub Actions it also shows as a run annotation."""
    print(f"! {message}", file=sys.stderr)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::error::{message}")


def warn(message: str) -> None:
    print(f"  ! {message}", file=sys.stderr)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{message}")


def dots(n: int) -> str:
    """12345 -> 12.345 (Dutch thousands separator)."""
    return f"{n:,}".replace(",", ".")


def notify(title: str, message: str, send: bool = True) -> None:
    """Notification to the phone via ntfy.sh (topic: NTFY_TOPIC). Never fails the run."""
    print(f"  melding: {title}: {message}")
    if not send:
        print("  (droog: melding niet verstuurd)")
        return
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        print("  (geen NTFY_TOPIC ingesteld: melding niet verstuurd)")
        return
    import requests
    try:
        r = requests.post(f"https://ntfy.sh/{topic}", data=message.encode("utf-8"),
                          headers={"Title": title, "Tags": "warning"}, timeout=30)
        r.raise_for_status()
        print("  melding verstuurd")
    except requests.RequestException as exc:
        warn(f"de melding via ntfy is niet verstuurd ({exc.__class__.__name__})")


# ---------------------------------------------------------------- parsing

def parse_episode(path: Path) -> dict:
    """Read front matter + chapters from an episode markdown file."""
    raw = path.read_text(encoding="utf-8")
    meta: dict = {}
    body = raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip().strip('"')
        body = m.group(2)

    chapters = []
    current = None
    for line in body.splitlines():
        # "## " = chapter, "### " = sub-chapter (e.g. the Visma | Lease a Bike angle)
        heading = re.match(r"^(#{2,3})\s+(.*)$", line)
        if heading:
            current = {"title": heading.group(2).strip(),
                       "level": len(heading.group(1)), "lines": []}
            chapters.append(current)
        elif current is not None:
            current["lines"].append(line)
    for ch in chapters:
        text = "\n".join(ch.pop("lines")).strip()
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)   # [link](url) -> link
        # Plain text for TTS: no markdown emphasis, no pipes from team names.
        ch["text"] = re.sub(r"[*_`#>]", "", text).replace("|", " ")
    chapters = [c for c in chapters if c["text"]]
    if not chapters:
        raise ValueError(f"{path.name}: no '## ' chapters with text found")
    if chapters[0]["level"] != 2:
        raise ValueError(f"{path.name}: the first heading must be a '## ' chapter")

    date = meta.get("date") or path.stem
    dt.date.fromisoformat(date)  # validate
    kind = meta.get("kind", "dagelijks")
    return {
        "id": path.stem,              # unique per episode, also with two on one day
        "date": date,
        "kind": kind,
        "label": meta.get("label", ""),
        "title": meta.get("title", f"Wielerbulletin {date}"),
        "summary": meta.get("summary", ""),
        "chapters": chapters,
        "hash": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
    }


# ---------------------------------------------------------------- TTS

def engines_of(cfg: dict) -> tuple[str, dict]:
    """The default engine ("engine") and the exceptions per kind ("engine_per_kind")."""
    def check(value, where: str) -> str:
        engine = str(value).strip().lower()
        if engine not in ENGINES:
            raise ValueError(f'{where} is "{engine}", verwacht: {" of ".join(ENGINES)}')
        return engine

    per_kind = cfg.get("engine_per_kind") or {}
    if not isinstance(per_kind, dict):
        raise ValueError('"engine_per_kind" moet de vorm {"soort": "engine"} hebben')
    return (check(cfg.get("engine", "piper"), '"engine"'),
            {str(kind).strip(): check(e, f'"engine_per_kind" > "{kind}"')
             for kind, e in per_kind.items()})


def piper_settings(cfg: dict) -> dict:
    """Voice, tempo and pauses from podcast.json ("piper")."""
    p = cfg.get("piper") or {}
    return {"voice": str(p.get("voice") or DEFAULT_VOICE).strip(),
            "tempo": float(p.get("tempo", PIPER_TEMPO)),
            "sentence_pause": float(p.get("sentence_pause", SENTENCE_PAUSE)),
            "paragraph_pause": float(p.get("paragraph_pause", PARAGRAPH_PAUSE)),
            "chapter_pause": float(p.get("chapter_pause", PAUSE_SECONDS))}


def elevenlabs_settings(cfg: dict, required: bool) -> dict:
    """Voice, model and voice_settings from podcast.json ("elevenlabs").

    "voice_settings" goes unchanged with every text-to-speech request; what is not
    in there stays the ElevenLabs default. required: an engine choice uses
    ElevenLabs, so the voice id must be there."""
    e = cfg.get("elevenlabs") or {}
    voice = (e.get("voices") or {}).get("A") or {}
    voice_id = str(voice.get("id", "")).strip()
    if required and not voice_id:
        raise ValueError('"elevenlabs" > "voices" > "A" > "id" ontbreekt')
    settings = dict(e.get("voice_settings") or {})
    for key in ("stability", "similarity_boost", "style"):
        value = settings.get(key)
        if value is not None and not (isinstance(value, (int, float)) and 0 <= value <= 1):
            raise ValueError(f'"elevenlabs" > "voice_settings" > "{key}" is {value!r}, '
                             "verwacht een getal van 0 tot en met 1")
    from_date = str(e.get("from_date") or "").strip()
    if from_date:
        dt.date.fromisoformat(from_date)   # validate
    return {"model": str(e.get("model") or DEFAULT_MODEL).strip(),
            "voice_id": voice_id,
            "voice_name": str(voice.get("name") or "A").strip(),
            "voice_settings": settings,
            "credit_margin": int(e.get("credit_margin", CREDIT_MARGIN)),
            "from_date": from_date,
            "chapter_pause": float(e.get("chapter_pause", PAUSE_SECONDS))}


_voice = None   # loaded once, on the first chapter


def piper_voice(settings: dict, voices_dir: Path):
    """The Piper voice (class Stem from maak_audio_lokaal.py), loaded on first use."""
    global _voice
    if _voice is None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from maak_audio_lokaal import Stem
        _voice = Stem(settings["voice"], tempo=settings["tempo"], stemmen_map=voices_dir)
        print(f"Piper voice: {settings['voice']} ({_voice.rate} Hz)")
    return _voice


def tts_piper(text: str, out: Path, settings: dict, voices_dir: Path) -> None:
    """Render one chapter to mp3 with Piper: paragraph by paragraph, with a
    short silence between sentences and between paragraphs."""
    voice = piper_voice(settings, voices_dir)
    from maak_audio_lokaal import stilte

    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    pcm = stilte(settings["paragraph_pause"], voice.rate).join(
        voice.spreek(p, zin_pauze=settings["sentence_pause"]) for p in paragraphs if p)
    if not pcm:
        raise RuntimeError("Piper returned no audio")
    # Piper gives raw 16-bit mono PCM; encode to the same mp3 format as the
    # pause in concat_with_pauses.
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(voice.rate),
         "-ac", "1", "-i", "-", "-ar", str(SAMPLE_RATE), "-b:a", "128k", str(out)],
        input=pcm, check=True)


def eleven_chunks(text: str, limit: int = ELEVEN_CHUNK) -> list[str]:
    """One chapter as it goes to ElevenLabs: whole paragraphs, grouped into
    requests of at most `limit` characters."""
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    chunks, cur = [], ""
    for p in filter(None, paragraphs):
        if cur and len(cur) + 2 + len(p) > limit:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks


def eleven_chars(ep: dict) -> int:
    """Number of characters ElevenLabs would get for this episode."""
    return sum(len(c) for ch in ep["chapters"] for c in eleven_chunks(ch["text"]))


def eleven_request(text: str, el: dict) -> tuple[str, dict]:
    """The text-to-speech request for one piece of text: voice in the URL, model and
    the voice_settings from podcast.json (stability, similarity_boost) in the body."""
    payload = {"text": text, "model_id": el["model"], "language_code": "nl"}
    if el["voice_settings"]:
        payload["voice_settings"] = el["voice_settings"]
    return f"{API_BASE}/text-to-speech/{el['voice_id']}", payload


def eleven_credit() -> tuple[int | None, str]:
    """Characters left this month at ElevenLabs (character_limit - character_count).
    Asking costs nothing. Returns (None, reason) if it cannot be asked."""
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        return None, "het secret ELEVENLABS_API_KEY ontbreekt"
    import requests
    why = ""
    for attempt in range(3):
        try:
            r = requests.get(f"{API_BASE}/user/subscription",
                             headers={"xi-api-key": key}, timeout=30)
        except requests.RequestException as exc:
            why = f"geen verbinding ({exc.__class__.__name__})"
        else:
            if r.status_code == 200:
                try:
                    data = r.json()
                    return int(data["character_limit"]) - int(data["character_count"]), ""
                except (ValueError, KeyError, TypeError):
                    return None, "onverwacht antwoord van ElevenLabs"
            why = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                print(f"  ! ElevenLabs: {why}: {r.text[:200]}", file=sys.stderr)
                break
        time.sleep(5 * (attempt + 1))
    return None, why


def eleven_post(url: str, payload: dict, out: Path) -> str:
    """Send one request; writes the mp3 and returns "" or the error."""
    import requests
    headers = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"],
               "Content-Type": "application/json", "Accept": "audio/mpeg"}
    last = ""
    for attempt in range(4):
        r = requests.post(url, params={"output_format": "mp3_44100_128"},
                          headers=headers, json=payload, timeout=300)
        if r.status_code == 200 and r.content:
            out.write_bytes(r.content)
            return ""
        last = f"HTTP {r.status_code}: {r.text[:300]}"
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(5 * (attempt + 1))
            continue
        break
    return last


def tts_elevenlabs(text: str, out: Path, el: dict) -> None:
    """Render one chapter to mp3 via ElevenLabs text-to-speech, the only endpoint that
    takes similarity_boost as well as stability. If it rejects a request, that piece
    goes to text-to-dialogue (stability only), with a warning on the run."""
    parts = []
    for i, chunk in enumerate(eleven_chunks(text)):
        part = out.with_name(f"{out.stem}-{i:02d}.mp3")
        url, payload = eleven_request(chunk, el)
        err = eleven_post(url, payload, part)
        if err:
            warn(f"text-to-speech lukte niet ({err}); verder met text-to-dialogue, "
                 "zonder similarity_boost")
            dialogue = {"inputs": [{"text": chunk, "voice_id": el["voice_id"]}],
                        "model_id": el["model"], "language_code": "nl"}
            if "stability" in el["voice_settings"]:
                dialogue["settings"] = {"stability": el["voice_settings"]["stability"]}
            err = eleven_post(f"{API_BASE}/text-to-dialogue", dialogue, part)
            if err:
                raise RuntimeError(f"ElevenLabs failed: {err}")
        parts.append(part)
    if len(parts) == 1:
        parts[0].replace(out)
        return
    # A long chapter went in several requests: join them with a short silence.
    gap = out.with_name(f"{out.stem}-gap.mp3")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         f"anullsrc=r={SAMPLE_RATE}:cl=mono", "-t", str(ELEVEN_CHUNK_PAUSE),
         "-b:a", "128k", str(gap)], check=True)
    listing = out.with_name(f"{out.stem}-list.txt")
    lines = []
    for i, part in enumerate(parts):
        if i:
            lines.append(f"file '{gap.as_posix()}'")
        lines.append(f"file '{part.as_posix()}'")
    listing.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-ac", "1", "-ar", str(SAMPLE_RATE), "-b:a", "128k", str(out)],
        check=True)


def tts_fake(text: str, out: Path) -> None:
    """Test mode: a speech-like tone whose length matches the text."""
    seconds = max(3.0, len(text) / 15.0)
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         f"sine=frequency=180:duration={seconds:.2f}",
         "-f", "lavfi", "-i", f"anoisesrc=d={seconds:.2f}:a=0.15",
         "-filter_complex",
         "[0][1]amix=inputs=2,volume='if(lt(mod(t,4.3),0.5),0.03,0.35+0.65*abs(sin(t*2.3)*sin(t*0.37)))':eval=frame",
         "-ar", str(SAMPLE_RATE), "-b:a", "128k", str(out)],
        check=True)


# ---------------------------------------------------------------- audio

def duration_of(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def concat_with_pauses(parts: list[Path], out: Path, workdir: Path,
                       pause_seconds: float = PAUSE_SECONDS) -> list[float]:
    """Join parts with silence; returns chapter start times in seconds.
    Uses the real (encoded) length of the pause so chapter times stay exact."""
    silence = workdir / "pause.mp3"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         f"anullsrc=r={SAMPLE_RATE}:cl=mono", "-t", str(pause_seconds),
         "-b:a", "128k", str(silence)], check=True)
    pause = duration_of(silence)

    listing = workdir / "list.txt"
    starts, t, lines = [], 0.0, []
    for i, part in enumerate(parts):
        if i:
            lines.append(f"file '{silence}'")
            t += pause
        starts.append(round(t, 2))
        lines.append(f"file '{part}'")
        t += duration_of(part)
    listing.write_text("\n".join(lines), encoding="utf-8")
    # Re-encode for a clean, gapless single file (mono 64 kbps keeps it small).
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-ac", "1", "-ar", str(SAMPLE_RATE),
         "-b:a", "96k", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", str(out)],
        check=True)
    return starts


def waveform_peaks(path: Path, count: int = PEAK_COUNT) -> list[float]:
    """RMS envelope of the file, normalised to 0..1, for the app's waveform."""
    pcm = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1",
         "-ar", "8000", "-f", "s16le", "-"],
        check=True, capture_output=True).stdout
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return [0.0] * count
    chunks = np.array_split(samples, count)
    rms = np.array([np.sqrt(np.mean(c ** 2)) if c.size else 0.0 for c in chunks])
    rms = rms / (rms.max() or 1.0)
    return [round(float(v) ** 0.7, 3) for v in rms]  # soft curve looks livelier


# ---------------------------------------------------------------- build

def cached_meta(ep: dict, audio_dir: Path) -> dict | None:
    """The stored metadata if exactly this script was rendered before, else None."""
    mp3 = audio_dir / f"{ep['id']}.mp3"
    meta_path = audio_dir / f"{ep['id']}.json"
    if mp3.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("hash") == ep["hash"]:
            return meta
    return None


def render_episode(ep: dict, audio_dir: Path, voice: dict) -> dict:
    """voice: {"tts": callable(text, out), "engine", "name", "model", "chapter_pause"}.
    Engine, voice and model are stored with the audio. Returns the metadata."""
    mp3 = audio_dir / f"{ep['id']}.mp3"
    meta_path = audio_dir / f"{ep['id']}.json"
    print(f"+ {ep['id']}: rendering {len(ep['chapters'])} chapters"
          f" ({sum(len(c['text']) for c in ep['chapters'])} chars, {voice['model']})")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        parts = []
        for i, ch in enumerate(ep["chapters"]):
            part = work / f"part{i:02d}.mp3"
            voice["tts"](ch["text"], part)
            parts.append(part)
            print(f"  - {ch['title']}: {duration_of(part):.1f}s")
        starts = concat_with_pauses(parts, mp3, work, voice["chapter_pause"])

    meta = {
        "hash": ep["hash"],
        "duration": round(duration_of(mp3), 2),
        "chapters": [{"title": c["title"], "start": s, "level": c["level"]}
                     for c, s in zip(ep["chapters"], starts)],
        "peaks": waveform_peaks(mp3),
        "model": voice["model"],
        "engine": voice["engine"],
        "voice": voice["name"],
    }
    if voice.get("note"):
        meta["note"] = voice["note"]
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", default="episodes")
    ap.add_argument("--store", default="store", help="persistent audio store (audio branch)")
    ap.add_argument("--fake-tts", action="store_true")
    ap.add_argument("--today", help="override today's date (YYYY-MM-DD) for testing")
    ap.add_argument("--voices", help="folder with Piper voices (default: voices, or PIPER_VOICES_DIR)")
    ap.add_argument("--config", help="podcast settings (default: podcast.json in the repo root)")
    ap.add_argument("--show-engine", action="store_true",
                    help="only print the voice choice (engine=..., voice=..., elevenlabs=...), for the workflow")
    ap.add_argument("--dry-run", action="store_true",
                    help="show which voice every new episode would get and each ElevenLabs request, "
                         "without rendering, sending or writing anything; costs no credit")
    ap.add_argument("--credit", type=int, metavar="N",
                    help="with --dry-run: pretend N characters are left at ElevenLabs")
    args = ap.parse_args()
    if args.credit is not None and not args.dry_run:
        ap.error("--credit only works together with --dry-run")

    # Names such as Pogačar must never break on a non-UTF-8 console (Windows).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    voices_dir = Path(args.voices or os.environ.get("PIPER_VOICES_DIR", "").strip() or "voices")

    # The voice choice: "engine" in podcast.json is the default, "engine_per_kind" the
    # exceptions per kind of episode; the settings per engine are below it.
    cfg_path = Path(args.config) if args.config else ROOT / "podcast.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        default, per_kind = engines_of(cfg)
        uses_eleven = "elevenlabs" in {default, *per_kind.values()}
        piper, eleven = piper_settings(cfg), elevenlabs_settings(cfg, uses_eleven)
    except (OSError, ValueError) as exc:
        annotate(f"{cfg_path.name}: {exc}")
        return 1
    if args.show_engine:
        print(f"engine={default}")
        print(f"voice={piper['voice']}")   # Piper is the default or the fallback: always needed
        print(f"elevenlabs={'true' if uses_eleven else 'false'}")
        for kind, e in per_kind.items():
            print(f"kind_{re.sub(r'[^A-Za-z0-9_]', '_', kind)}={e}")
        if uses_eleven:
            print(f"elevenlabs_voice={eleven['voice_name']}")
            print(f"elevenlabs_voice_id={eleven['voice_id']}")
            print(f"model={eleven['model']}")
            for key, value in eleven["voice_settings"].items():
                print(f"{key}={value}")
        return 0

    title = str(cfg.get("title") or "Wielerbulletin")

    def piper_choice(note: str = "") -> dict:
        return {"engine": "piper", "name": piper["voice"], "model": f"piper:{piper['voice']}",
                "chapter_pause": piper["chapter_pause"], "note": note,
                "tts": lambda text, out: tts_piper(text, out, piper, voices_dir)}

    def pick_voice(ep: dict) -> dict:
        """The voice for one episode that has to be rendered. For ElevenLabs this asks
        how much credit is left; too little (or unknown) means Piper plus a notification."""
        if args.fake_tts:
            return {"engine": "fake", "name": "fake", "model": "fake",
                    "chapter_pause": PAUSE_SECONDS, "tts": tts_fake}
        if per_kind.get(ep["kind"], default) == "piper":
            return piper_choice()
        if eleven["from_date"] and ep["date"] < eleven["from_date"]:
            print(f"  {ep['id']}: ElevenLabs geldt vanaf {eleven['from_date']}, dus Piper")
            return piper_choice(f"ElevenLabs geldt vanaf {eleven['from_date']}")
        what = "special" if ep["kind"] == "special" else "aflevering"
        chars, margin = eleven_chars(ep), eleven["credit_margin"]
        left, why = (args.credit, "") if args.credit is not None else eleven_credit()
        if left is None and args.dry_run:
            print(f"  {ep['id']}: tegoed niet opgevraagd ({why}); hieronder wat er bij "
                  "voldoende tegoed gebeurt")
        elif left is None:
            choice = piper_choice(f"ElevenLabs-tegoed niet op te vragen ({why})")
            choice["notice"] = (f"ElevenLabs-tegoed niet op te vragen ({why}), "
                                f"{what} met Piper ingesproken")
            return choice
        elif left < chars + margin:
            choice = piper_choice("ElevenLabs-tegoed bijna op")
            choice["notice"] = (f"ElevenLabs-tegoed bijna op, {what} met Piper ingesproken "
                                f"(nog {dots(left)} tekens, nodig {dots(chars)} plus "
                                f"{dots(margin)} reserve)")
            return choice
        else:
            print(f"  {ep['id']}: ElevenLabs-tegoed nog {dots(left)} tekens, nodig {dots(chars)} "
                  f"plus {dots(margin)} reserve: genoeg")
        return {"engine": "elevenlabs", "name": eleven["voice_name"], "model": eleven["model"],
                "chapter_pause": eleven["chapter_pause"], "note": "",
                "tts": lambda text, out: tts_elevenlabs(text, out, eleven)}

    def show_plan(ep: dict, voice: dict) -> None:
        """--dry-run: what would happen with this episode; nothing is sent."""
        chars = sum(len(c["text"]) for c in ep["chapters"])
        print(f"+ {ep['id']} ({ep['kind']}): {voice['engine']}, stem {voice['name']}, "
              f"{len(ep['chapters'])} hoofdstukken, {chars} tekens")
        if voice["engine"] != "elevenlabs":
            return
        sent = []
        for ch in ep["chapters"]:
            for chunk in eleven_chunks(ch["text"]):
                url, payload = eleven_request(chunk, eleven)
                shown = {k: v for k, v in payload.items() if k != "text"}
                print(f"    [niet verstuurd] POST {url}?output_format=mp3_44100_128")
                print(f"      {json.dumps(shown, ensure_ascii=False)}")
                print(f"      tekst: {len(chunk)} tekens, begint met \"{chunk[:48]}\"")
                sent.append(len(chunk))
        print(f"  = {ep['id']}: {len(sent)} verzoeken, samen {sum(sent)} tekens (niets verstuurd)")

    if args.dry_run:
        print("DROOG: er wordt niets ingesproken, verstuurd of bewaard.")
    print(f"Engine: {default}"
          + "".join(f", {kind}: {e}" for kind, e in per_kind.items())
          + f" | piper: {piper['voice']}, tempo {piper['tempo']}, pauses "
            f"{piper['sentence_pause']}/{piper['paragraph_pause']}/{piper['chapter_pause']} s"
          + (f" | elevenlabs: {eleven['voice_name']} ({eleven['voice_id']}), {eleven['model']}, "
             f"{json.dumps(eleven['voice_settings'])}" if uses_eleven else ""))

    # Every real run logs the ElevenLabs credit (asking costs nothing), so a key that is
    # missing, expired or not allowed to read the credit shows up before the next special.
    if uses_eleven and not (args.dry_run or args.fake_tts):
        left, why = eleven_credit()
        if left is None:
            warn(f"ElevenLabs-tegoed niet op te vragen ({why}); een aflevering voor ElevenLabs "
                 "wordt dan met Piper ingesproken")
        else:
            print(f"ElevenLabs-tegoed: nog {dots(left)} tekens deze maand")

    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    cutoff = today - dt.timedelta(days=KEEP_DAYS - 1)
    cutoff_special = today - dt.timedelta(days=KEEP_DAYS_SPECIAL - 1)
    store = Path(args.store)
    audio_dir = store / "audio"
    if not args.dry_run:
        audio_dir.mkdir(parents=True, exist_ok=True)

    feed = []
    new: list[str] = []         # ids rendered in this run (for the notification)
    protect: set[str] = set()   # ids whose render failed: keep their old audio
    failed_today = 0      # episodes dated today (or unparseable) that could not be built
    for path in sorted(Path(args.episodes).glob("*.md"), reverse=True):
        try:
            ep = parse_episode(path)
        except ValueError as exc:
            annotate(str(exc))
            failed_today += 1
            continue
        limit = cutoff if ep["kind"] == "dagelijks" else cutoff_special
        if dt.date.fromisoformat(ep["date"]) < limit:
            continue
        meta = cached_meta(ep, audio_dir)
        if meta is not None:
            print(f"= {ep['id']}: up to date")
        else:
            try:
                voice = pick_voice(ep)
                if args.dry_run:
                    show_plan(ep, voice)
                else:
                    meta = render_episode(ep, audio_dir, voice)
            except Exception as exc:  # keep older episodes publishable
                annotate(f"{ep['id']}: {exc}")
                protect.add(ep["id"])
                if ep["date"] == today.isoformat():
                    failed_today += 1
                continue
            if voice.get("notice"):   # rendered with Piper instead of ElevenLabs
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    print(f"::warning::{ep['id']}: {voice['notice']}")
                notify(title, voice["notice"], send=not args.dry_run)
            new.append(ep["id"])
        if args.dry_run:
            continue
        feed.append({
            "id": ep["id"],
            "date": ep["date"],
            "kind": ep["kind"],
            "label": ep["label"],
            "title": ep["title"],
            "summary": ep["summary"],
            "audio": f"audio/{ep['id']}.mp3?v={meta['hash']}",
            "duration": meta["duration"],
            "chapters": meta["chapters"],
            "peaks": meta["peaks"],
        })

    if args.dry_run:
        print(f"DROOG: zou inspreken: {', '.join(new) or 'niets'}; niets verstuurd, niets bewaard.")
        return 0

    # Newest first; on a day with two episodes the daily bulletin comes first.
    feed.sort(key=lambda e: (e["date"], e["kind"] == "dagelijks"), reverse=True)

    # Prune audio that fell out of the window.
    keep = {e["id"] for e in feed} | protect
    for f in audio_dir.iterdir():
        if f.stem not in keep:
            f.unlink()
            print(f"- pruned {f.name}")

    (store / "feed.json").write_text(json.dumps({
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "episodes": feed,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    # For the workflow: which episodes are new (decides whether a notification is sent).
    (store / "new_episodes.txt").write_text("\n".join(new), encoding="utf-8")
    print(f"feed.json: {len(feed)} episodes, new: {', '.join(new) or 'none'}")
    # Fail the run (and notify) if any of today's episodes could not be built;
    # older episodes that fail are logged but do not block publishing.
    return 1 if failed_today else 0


if __name__ == "__main__":
    sys.exit(main())
