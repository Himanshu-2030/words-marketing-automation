#!/usr/bin/env python3
"""
Ingests all downloaded MP3 songs from the project root folder:
1. Deduplicates files (e.g. ' (1).mp3' copies) by SHA-256 hash.
2. Moves all raw MP3s out of the root directory into assets/audio/raw_library/.
3. Skips mood-mismatched tracks (scary, creepy, horror, etc.).
4. Automatically finds the richest 10s segment in each full-length song, applies
   EBU R128 loudness normalization (-16 LUFS) + smooth qsin fade-in/fade-out
   (zero instant-loud spikes, zero abrupt cuts).
5. Saves mastered .aac clips to assets/audio/vault/ and uploads them to Google Drive.
"""

import hashlib
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import BASE_DIR, GOOGLE_DRIVE_AUDIO_FOLDER_ID
from core.audio_engine import (
    AVOID_HEAVY_MOOD_KEYWORDS,
    VAULT_DIR,
    _list_drive_audio_files,
    _probe_segment_loudness,
)
from core.google_drive_storage import GoogleDriveStorage
from database.db import log_event
from googleapiclient.http import MediaFileUpload

RAW_LIBRARY_DIR = BASE_DIR / "assets/audio/raw_library"
CLIP_DURATION = 10.0


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_slug(filename: str) -> str:
    stem = Path(filename).stem.lower()
    stem = re.sub(r"\s*\(\d+\)$", "", stem)
    stem = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
    return f"lib_{stem[:64]}.aac"


def get_duration(audio_path: Path) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(res.stdout.strip())
    except Exception:
        return 0.0


def master_root_song(raw_path: Path, out_path: Path) -> Tuple[bool, str]:
    """Finds the best 10s segment and masters it with smooth fades and loudnorm."""
    if out_path.exists() and out_path.stat().st_size > 10000:
        return True, f"Already mastered: {out_path.name}"

    dur = get_duration(raw_path)
    if dur <= 1.0:
        return False, f"Invalid duration for {raw_path.name}"

    if dur > CLIP_DURATION + 4.0:
        max_start = dur - CLIP_DURATION - 1.0
        candidates = [
            max_start * 0.20,
            max_start * 0.35,
            max_start * 0.50,
            max_start * 0.65,
        ]
        scored = [(_probe_segment_loudness(raw_path, c, CLIP_DURATION), c) for c in candidates]
        best_db, offset = max(scored, key=lambda x: x[0])
        if best_db < -48.0:
            return False, f"Track too silent ({best_db:.1f} dB): {raw_path.name}"
    else:
        offset = 0.0

    actual_dur = min(CLIP_DURATION, dur - offset)
    fade_out_start = max(0.5, actual_dur - 0.90)

    filter_expr = (
        "highpass=f=35,"
        "lowpass=f=15000,"
        "equalizer=f=140:t=q:w=1.0:g=1.6,"
        "equalizer=f=3200:t=q:w=1.0:g=1.0,"
        "loudnorm=I=-16:TP=-1.5:LRA=11,"
        "afade=t=in:st=0:d=0.90:curve=qsin,"
        f"afade=t=out:st={fade_out_start:.2f}:d=0.90:curve=qsin"
    )

    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{offset:.2f}",
        "-t", f"{actual_dur + 0.5:.2f}",
        "-i", str(raw_path),
        "-af", filter_expr,
        "-t", f"{actual_dur:.2f}",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ac", "2",
        str(out_path),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        return False, f"FFmpeg error on {raw_path.name}: {res.stderr[-200:]}"
    return True, f"Mastered {out_path.name} (offset={offset:.1f}s)"


def main():
    RAW_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    VAULT_DIR.mkdir(parents=True, exist_ok=True)

    root_mp3s = sorted(BASE_DIR.glob("*.mp3"))
    print(f"Found {len(root_mp3s)} MP3 files in root directory.")

    # 1. Move all root MP3s into assets/audio/raw_library/ & deduplicate
    seen_hashes = set()
    # Pre-index any existing raw_library files
    for existing in RAW_LIBRARY_DIR.glob("*.mp3"):
        seen_hashes.add(file_sha256(existing))

    unique_to_process: List[Tuple[Path, Path]] = []
    skipped_dupes = 0
    skipped_mood = 0

    for mp3 in root_mp3s:
        dest = RAW_LIBRARY_DIR / mp3.name
        h = file_sha256(mp3)
        if not dest.exists():
            shutil.move(str(mp3), str(dest))
        else:
            mp3.unlink()

        if h in seen_hashes:
            skipped_dupes += 1
            continue
        seen_hashes.add(h)

        lower_name = dest.stem.lower()
        if any(bad in lower_name for bad in AVOID_HEAVY_MOOD_KEYWORDS):
            skipped_mood += 1
            print(f"  [SKIP MOOD] {dest.name}")
            continue

        out_aac = VAULT_DIR / clean_slug(dest.name)
        unique_to_process.append((dest, out_aac))

    # Also catch any raw_library MP3s not yet mastered
    for raw_file in sorted(RAW_LIBRARY_DIR.glob("*.mp3")):
        lower_name = raw_file.stem.lower()
        if any(bad in lower_name for bad in AVOID_HEAVY_MOOD_KEYWORDS):
            continue
        out_aac = VAULT_DIR / clean_slug(raw_file.name)
        if not out_aac.exists() and (raw_file, out_aac) not in unique_to_process:
            unique_to_process.append((raw_file, out_aac))

    print(f"Moved root MP3s to {RAW_LIBRARY_DIR}.")
    print(f"Skipped {skipped_dupes} duplicate(s), {skipped_mood} mood-mismatched track(s).")
    print(f"Mastering {len(unique_to_process)} unique tracks into {VAULT_DIR}...")

    mastered_files: List[Path] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(master_root_song, raw, out): out for raw, out in unique_to_process}
        for fut in as_completed(futures):
            out = futures[fut]
            ok, msg = fut.result()
            if ok:
                mastered_files.append(out)
            else:
                print(f"  [WARN] {msg}")

    print(f"Successfully mastered {len(mastered_files)} tracks locally.")

    # 2. Upload new mastered tracks to Google Drive Words_Audio_Vault
    storage = GoogleDriveStorage()
    service = storage.service
    folder_id = GOOGLE_DRIVE_AUDIO_FOLDER_ID

    if not service or not folder_id:
        print("[ERROR] Google Drive not authenticated; skipping cloud upload.")
        return

    drive_files = _list_drive_audio_files(service, folder_id)
    existing_drive_names = {f["name"] for f in drive_files}
    print(f"Existing tracks in Google Drive Audio Vault: {len(existing_drive_names)}")

    to_upload = [p for p in sorted(VAULT_DIR.glob("lib_*.aac")) if p.name not in existing_drive_names]
    print(f"Uploading {len(to_upload)} new mastered tracks to Google Drive...")

    uploaded = 0
    for idx, p in enumerate(to_upload, 1):
        try:
            metadata = {"name": p.name, "parents": [folder_id]}
            media = MediaFileUpload(str(p), mimetype="audio/aac", resumable=False)
            service.files().create(body=metadata, media_body=media, fields="id").execute()
            uploaded += 1
            if uploaded % 20 == 0 or uploaded == len(to_upload):
                print(f"  Uploaded {uploaded}/{len(to_upload)} tracks...")
        except Exception as e:
            print(f"  [ERROR] Failed uploading {p.name}: {e}")

    log_event("INFO", "ingest_root_music", f"Ingested {len(mastered_files)} mastered tracks, uploaded {uploaded} to Drive.")
    print(f"DONE! Total new uploaded: {uploaded}. Drive vault now has {len(existing_drive_names) + uploaded} tracks.")


if __name__ == "__main__":
    main()
