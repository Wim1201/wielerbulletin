#!/usr/bin/env python3
"""
Build the Wielerbulletin feed.

For every script in episodes/*.md (last KEEP_DAYS days) this:
  1. splits the script into chapters (## headings),
  2. renders each chapter with Piper (free offline voice, pip package piper-tts;
     the Piper code is shared with maak_audio_lokaal.py),
  3. joins the chapters into one mp3 with a short pause in between,
  4. stores chapter start times and a waveform envelope for the app,
  5. writes feed.json and removes audio older than KEEP_DAYS.

Already rendered episodes are skipped (keyed on a hash of the script), so a
re-run only renders what is new. No accounts, API keys or secrets are needed.

The voice is PIPER_VOICE (default nl_NL-ronnie-medium); it is downloaded once
from Hugging Face into --voices (the workflow caches that folder).

Usage:
  python scripts/build_episodes.py --episodes episodes --store store
  python scripts/build_episodes.py ... --fake-tts     # test without Piper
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
from pathlib import Path

import numpy as np

DEFAULT_VOICE = "nl_NL-ronnie-medium"
PIPER_TEMPO = 1.1           # Piper length_scale: >1 is a little calmer
SENTENCE_PAUSE = 0.4        # seconds of silence between two sentences
PARAGRAPH_PAUSE = 0.4       # seconds of silence between two paragraphs
KEEP_DAYS = int(os.environ.get("KEEP_DAYS", "14"))
# Specials (e.g. the weekly Friday special) are kept longer than the daily bulletin.
KEEP_DAYS_SPECIAL = int(os.environ.get("KEEP_DAYS_SPECIAL", "56"))
PAUSE_SECONDS = 0.8
PEAK_COUNT = 240
SAMPLE_RATE = 44100


def annotate(message: str) -> None:
    """Print an error; on GitHub Actions it also shows as a run annotation."""
    print(f"! {message}", file=sys.stderr)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::error::{message}")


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

_voice = None   # loaded once, on the first chapter


def voice_name() -> str:
    return os.environ.get("PIPER_VOICE", "").strip() or DEFAULT_VOICE


def piper_voice():
    """The Piper voice (class Stem from maak_audio_lokaal.py), loaded on first use."""
    global _voice
    if _voice is None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from maak_audio_lokaal import Stem
        voices = Path(os.environ.get("PIPER_VOICES_DIR", "").strip() or "voices")
        _voice = Stem(voice_name(), tempo=PIPER_TEMPO, stemmen_map=voices)
        print(f"Piper voice: {voice_name()} ({_voice.rate} Hz)")
    return _voice


def tts_piper(text: str, out: Path) -> None:
    """Render one chapter to mp3 with Piper: paragraph by paragraph, with a
    short silence between sentences and between paragraphs."""
    voice = piper_voice()
    from maak_audio_lokaal import stilte

    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    pcm = stilte(PARAGRAPH_PAUSE, voice.rate).join(
        voice.spreek(p, zin_pauze=SENTENCE_PAUSE) for p in paragraphs if p)
    if not pcm:
        raise RuntimeError("Piper returned no audio")
    # Piper gives raw 16-bit mono PCM; encode to the same mp3 format as the
    # pause in concat_with_pauses.
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(voice.rate),
         "-ac", "1", "-i", "-", "-ar", str(SAMPLE_RATE), "-b:a", "128k", str(out)],
        input=pcm, check=True)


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


def concat_with_pauses(parts: list[Path], out: Path, workdir: Path) -> list[float]:
    """Join parts with silence; returns chapter start times in seconds.
    Uses the real (encoded) length of the pause so chapter times stay exact."""
    silence = workdir / "pause.mp3"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         f"anullsrc=r={SAMPLE_RATE}:cl=mono", "-t", str(PAUSE_SECONDS),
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

def render_episode(ep: dict, audio_dir: Path, fake: bool) -> dict:
    mp3 = audio_dir / f"{ep['id']}.mp3"
    meta_path = audio_dir / f"{ep['id']}.json"
    if mp3.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("hash") == ep["hash"]:
            print(f"= {ep['id']}: up to date")
            return meta

    print(f"+ {ep['id']}: rendering {len(ep['chapters'])} chapters"
          f" ({sum(len(c['text']) for c in ep['chapters'])} chars)")
    tts = tts_fake if fake else tts_piper
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        parts = []
        for i, ch in enumerate(ep["chapters"]):
            part = work / f"part{i:02d}.mp3"
            tts(ch["text"], part)
            parts.append(part)
            print(f"  - {ch['title']}: {duration_of(part):.1f}s")
        starts = concat_with_pauses(parts, mp3, work)

    meta = {
        "hash": ep["hash"],
        "duration": round(duration_of(mp3), 2),
        "chapters": [{"title": c["title"], "start": s, "level": c["level"]}
                     for c, s in zip(ep["chapters"], starts)],
        "peaks": waveform_peaks(mp3),
        "model": "fake" if fake else f"piper:{voice_name()}",
    }
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", default="episodes")
    ap.add_argument("--store", default="store", help="persistent audio store (audio branch)")
    ap.add_argument("--fake-tts", action="store_true")
    ap.add_argument("--today", help="override today's date (YYYY-MM-DD) for testing")
    ap.add_argument("--voices", help="folder with Piper voices (default: voices, or PIPER_VOICES_DIR)")
    args = ap.parse_args()

    # Names such as Pogačar must never break on a non-UTF-8 console (Windows).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if args.voices:
        os.environ["PIPER_VOICES_DIR"] = args.voices

    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    cutoff = today - dt.timedelta(days=KEEP_DAYS - 1)
    cutoff_special = today - dt.timedelta(days=KEEP_DAYS_SPECIAL - 1)
    store = Path(args.store)
    audio_dir = store / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    feed = []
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
        try:
            meta = render_episode(ep, audio_dir, args.fake_tts)
        except Exception as exc:  # keep older episodes publishable
            annotate(f"{ep['id']}: {exc}")
            protect.add(ep["id"])
            if ep["date"] == today.isoformat():
                failed_today += 1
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
    print(f"feed.json: {len(feed)} episodes")
    # Fail the run (and notify) if any of today's episodes could not be built;
    # older episodes that fail are logged but do not block publishing.
    return 1 if failed_today else 0


if __name__ == "__main__":
    sys.exit(main())
