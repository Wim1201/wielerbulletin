#!/usr/bin/env python3
r"""
Proefopnamen om Piper-stemmen te vergelijken.

Leest de eerste alinea's van een aflevering voor met een aantal stemmen en zet per stem een mp3
in audio\proef\ (en een kopie in iCloud Drive\Podcasts, als die map bestaat).

  python scripts\proef_stemmen.py 2026-12-01
  python scripts\proef_stemmen.py 2026-12-01 --stemmen nl_NL-pim-medium nl_NL-ronnie-medium
  python scripts\proef_stemmen.py 2026-12-01 --alineas 3 --tempo 1.05 --zin-pauze 0.3 --geen-icloud

Stemmen die al in %USERPROFILE%\week-in-commentaren\voices staan worden daar gelezen; andere
worden gedownload naar voices\ in deze map (ongeveer 60 MB per stem). Een stem die niet bestaat
wordt overgeslagen. De stem van de pijplijn verandert hier niet door: die staat in
podcast.json ("engine" en "piper" > "voice").
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from maak_audio_lokaal import AUDIO_DIR, ICLOUD, ROOT, Stem, lees_aflevering, naar_mp3, stilte

STEMMEN = ["nl_BE-nathalie-medium", "nl_BE-rdh-medium", "nl_NL-pim-medium", "nl_NL-ronnie-medium"]
GEDEELDE_STEMMEN = Path.home() / "week-in-commentaren" / "voices"
KBPS = 96   # zelfde kwaliteit als de afleveringen in de app


def stemmen_map(key: str) -> Path:
    """De gedeelde map als de stem daar al staat, anders voices\\ in deze map."""
    if (GEDEELDE_STEMMEN / f"{key}.onnx").exists() and (GEDEELDE_STEMMEN / f"{key}.onnx.json").exists():
        return GEDEELDE_STEMMEN
    return ROOT / "voices"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("id", help="aflevering-ID, bijvoorbeeld 2026-12-01")
    ap.add_argument("--stemmen", nargs="+", default=STEMMEN)
    ap.add_argument("--alineas", type=int, default=2, help="aantal alinea's vanaf het begin")
    ap.add_argument("--tempo", type=float, default=1.1, help="Piper length_scale (>1 is rustiger)")
    ap.add_argument("--zin-pauze", type=float, default=0.4, help="seconden stilte tussen zinnen")
    ap.add_argument("--geen-icloud", action="store_true")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")

    ep = lees_aflevering(ROOT / "episodes" / f"{args.id}.md")
    alineas = [b["tekst"] for t in ep["themas"] for b in t["beurten"]][:args.alineas]
    print(f"{len(alineas)} alinea's, {sum(len(a.split()) for a in alineas)} woorden")

    uit_map = AUDIO_DIR / "proef"
    uit_map.mkdir(parents=True, exist_ok=True)
    gemaakt = 0
    for key in args.stemmen:
        try:
            stem = Stem(key, tempo=args.tempo, stemmen_map=stemmen_map(key))
        except Exception as e:  # noqa: BLE001  (onbekende stem, download mislukt)
            print(f"OVERGESLAGEN {key}: {e}")
            continue
        pauze = stilte(args.zin_pauze, stem.rate)
        pcm = pauze.join(stem.spreek(a, zin_pauze=args.zin_pauze) for a in alineas)
        mp3 = uit_map / f"{args.id}-piper-{key}.mp3"
        naar_mp3(pcm, stem.rate, mp3, KBPS)
        print(f"{key}: {mp3} ({len(pcm) / 2 / stem.rate:.0f} s)")
        gemaakt += 1
        if not args.geen_icloud and ICLOUD.parent.exists():
            ICLOUD.mkdir(exist_ok=True)
            naam = key.split("-")[1].capitalize()
            doel = ICLOUD / f"Proef Piper {naam} ({key.split('-')[0]}) {args.id}.mp3"
            shutil.copyfile(mp3, doel)
            print(f"  in iCloud Drive: {doel.name}")
    return 0 if gemaakt else 1


if __name__ == "__main__":
    sys.exit(main())
