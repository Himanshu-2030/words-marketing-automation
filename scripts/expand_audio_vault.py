#!/usr/bin/env python3
"""
Audio Vault Expansion Engine:
Mass-produces 80+ unique high-fidelity audio tracks from master classical & neoclassical
recordings by slicing across musical movements and applying dual mastering profiles
(Normal Crisp Grand Piano and 432Hz Slowed + Cathedral Reverb).
Uploads all unique tracks directly to Google Drive (Words_Audio_Vault).
"""

import os
import sys
import subprocess
from pathlib import Path

# Add project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import BASE_DIR, TEMP_DIR, GOOGLE_DRIVE_AUDIO_FOLDER_ID
from core.audio_engine import master_audio_clip
from core.google_drive_storage import GoogleDriveStorage
from database.db import log_event
from googleapiclient.http import MediaFileUpload

VAULT_DIR = BASE_DIR / "assets/audio/vault"
EXPANDED_DIR = VAULT_DIR / "expanded"


def get_duration(audio_path: Path) -> float:
    """Returns duration in seconds using ffprobe."""
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(audio_path)
            ],
            capture_output=True,
            text=True,
            check=True
        )
        return float(res.stdout.strip())
    except Exception:
        return 0.0


def expand_and_upload_vault(clip_duration: float = 7.5, step_interval: float = 14.0):
    """
    Slices master audio recordings into unique movements and uploads them to Google Drive.
    """
    EXPANDED_DIR.mkdir(parents=True, exist_ok=True)
    storage = GoogleDriveStorage()
    service = storage.service
    folder_id = GOOGLE_DRIVE_AUDIO_FOLDER_ID

    if not service or not folder_id:
        print("[ERROR] Google Drive service not authenticated.")
        return

    # 1. Fetch existing filenames in Google Drive to prevent duplicates
    q = f"'{folder_id}' in parents and trashed = false"
    res = service.files().list(q=q, fields="files(id, name)").execute()
    existing_in_drive = {f["name"] for f in res.get("files", [])}
    print(f"Current tracks in Google Drive Audio Vault: {len(existing_in_drive)}")

    # 2. Master recordings to slice
    master_files = [
        ("satie_gymno", VAULT_DIR / "satie_gymnopedie_full.mp3"),
        ("chopin_nocturne", VAULT_DIR / "chopin_nocturne_levy.flac"),
        ("satie_gnoss", VAULT_DIR / "satie_gnossienne_1.ogg")
    ]

    newly_created = 0
    newly_uploaded = 0

    for prefix, master_path in master_files:
        if not master_path.exists():
            continue

        total_dur = get_duration(master_path)
        print(f"\nProcessing master: {master_path.name} ({total_dur:.1f}s)...")

        offset = 0.0
        part_idx = 1

        while offset + clip_duration <= total_dur:
            for style in ["normal", "slowed_reverb"]:
                track_name = f"{prefix}_part_{part_idx:02d}_{style}.aac"
                local_clip = EXPANDED_DIR / track_name

                # Render if not locally cached
                if not local_clip.exists():
                    try:
                        master_audio_clip(
                            input_audio=master_path,
                            output_audio=local_clip,
                            duration_seconds=clip_duration,
                            start_offset_seconds=offset,
                            style=style
                        )
                        newly_created += 1
                    except Exception as e:
                        print(f"Failed to master {track_name}: {e}")
                        continue

                # Upload to Google Drive if not already present
                if track_name not in existing_in_drive and local_clip.exists():
                    try:
                        meta = {
                            "name": track_name,
                            "parents": [folder_id],
                            "mimeType": "audio/aac"
                        }
                        media = MediaFileUpload(str(local_clip), mimetype="audio/aac", resumable=False)
                        service.files().create(body=meta, media_body=media).execute()
                        existing_in_drive.add(track_name)
                        newly_uploaded += 1
                        print(f"  -> Uploaded to Google Drive: {track_name}")
                    except Exception as e:
                        print(f"  -> Upload failed for {track_name}: {e}")

            part_idx += 1
            offset += step_interval

    print(f"\n[DONE] Vault Expansion Complete!")
    print(f"Created locally:  {newly_created} tracks")
    print(f"Uploaded to Drive: {newly_uploaded} tracks")
    print(f"Total audio tracks now in Google Drive: {len(existing_in_drive)}")


if __name__ == "__main__":
    expand_and_upload_vault()
