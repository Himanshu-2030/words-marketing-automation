"""
Audio Engine for Words & Thoughtful Tone.
Manages the Unlimited Audio Vault, smart track selection, and dynamic mastering profiles.
Supports:
- Normal Master (Original high-fidelity studio acoustic)
- Slowed + Cathedral Reverb Master (0.90x speed, 432Hz warmth, spatial echo)
- Rain + Keys Ambient Fusion
"""

import os
import random
import subprocess
from pathlib import Path
from typing import Optional, List, Tuple

from config.settings import BASE_DIR, TEMP_DIR, GOOGLE_DRIVE_AUDIO_FOLDER_ID
from database.db import log_event

VAULT_DIR = BASE_DIR / "assets/audio/vault"


def sync_audio_vault_from_drive() -> List[Path]:
    """
    Synchronizes audio tracks from Google Drive (Words_Audio_Vault) into local assets/audio/vault.
    Allows 24/7 cloud runners (GitHub Actions) and local scripts to pull tracks directly from Drive.
    """
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    folder_id = GOOGLE_DRIVE_AUDIO_FOLDER_ID
    if not folder_id:
        return get_all_vault_tracks()

    try:
        from core.google_drive_storage import GoogleDriveStorage
        import io
        from googleapiclient.http import MediaIoBaseDownload

        storage = GoogleDriveStorage()
        service = storage.service
        if not service:
            return get_all_vault_tracks()

        # Query all audio files in the Drive folder
        q = f"'{folder_id}' in parents and trashed = false"
        res = service.files().list(q=q, fields="files(id, name, mimeType)").execute()
        drive_files = res.get("files", [])

        synced = []
        for df in drive_files:
            name = df["name"]
            fid = df["id"]
            # Save into assets/audio/vault/
            local_path = VAULT_DIR / name
            if not local_path.exists():
                request = service.files().get_media(fileId=fid)
                fh = io.BytesIO()
                downloader = MediaIoBaseDownload(fh, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                local_path.write_bytes(fh.getvalue())
                log_event("INFO", "audio_engine", f"Downloaded track from Google Drive: {name}")
            synced.append(local_path)

        return synced if synced else get_all_vault_tracks()
    except Exception as e:
        log_event("WARNING", "audio_engine", f"Google Drive audio sync warning: {e}")
        return get_all_vault_tracks()


def get_all_vault_tracks() -> List[Path]:
    """Finds all audio files across all genre subfolders in the vault."""
    if not VAULT_DIR.exists():
        return []
    valid_exts = {".mp3", ".wav", ".aac", ".m4a", ".ogg", ".flac"}
    return [p for p in VAULT_DIR.rglob("*") if p.suffix.lower() in valid_exts and p.is_file()]


def get_drive_vault_tracks_count() -> int:
    """
    Returns the real count of audio tracks stored in Google Drive Words_Audio_Vault.
    Ensures cloud runners (GitHub Actions) accurately report cloud vault size.
    """
    if GOOGLE_DRIVE_AUDIO_FOLDER_ID:
        try:
            from core.google_drive_storage import GoogleDriveStorage
            storage = GoogleDriveStorage()
            service = storage.service
            if service:
                q = f"'{GOOGLE_DRIVE_AUDIO_FOLDER_ID}' in parents and trashed = false"
                res = service.files().list(q=q, fields="files(id)", pageSize=1000).execute()
                drive_count = len(res.get("files", []))
                if drive_count > 0:
                    return drive_count
        except Exception as e:
            log_event("WARNING", "audio_engine", f"Drive audio count query failed: {e}")

    # Fallback to local count if Drive unreachable
    return len(get_all_vault_tracks())


def pick_random_vault_track(genre: Optional[str] = None) -> Optional[Path]:
    """Picks a random audio track from the vault, optionally filtered by genre folder."""
    if genre:
        genre_dir = VAULT_DIR / genre
        if genre_dir.exists():
            valid_exts = {".mp3", ".wav", ".aac", ".m4a", ".ogg"}
            tracks = [p for p in genre_dir.glob("*") if p.suffix.lower() in valid_exts]
            if tracks:
                return random.choice(tracks)

    all_tracks = get_all_vault_tracks()
    if not all_tracks:
        all_tracks = sync_audio_vault_from_drive()
    return random.choice(all_tracks) if all_tracks else None


def master_audio_clip(
    input_audio: Path,
    output_audio: Path,
    duration_seconds: float = 7.0,
    start_offset_seconds: float = 8.0,
    style: str = "normal"
) -> Path:
    """
    Masters an audio clip for a 9:16 Reel.
    If the track is already a short clip (< 15s), starts from 0s.
    Styles:
    - 'normal': Crisp high-fidelity original master with gentle fades.
    - 'slowed_reverb': 0.90x speed, 432Hz warm pitch shift, deep cathedral echo.
    - 'subtle_reverb': Original speed with warm room reverb.
    """
    output_audio.parent.mkdir(parents=True, exist_ok=True)

    # Check track duration to avoid seeking past EOF on short AI clips
    offset = start_offset_seconds
    try:
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_audio)
        ]
        res = subprocess.run(probe_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        track_dur = float(res.stdout.strip())
        if track_dur <= duration_seconds + offset:
            offset = 0.0
    except Exception:
        offset = 0.0

    if style == "slowed_reverb":
        filter_expr = (
            "[0:a]asetrate=44100*0.90,aresample=44100,"
            "aecho=0.8:0.75:80|140:0.35|0.25,"
            f"afade=t=in:st=0:d=0.3,afade=t=out:st={duration_seconds - 0.8}:d=0.8,volume=1.2[a]"
        )
    elif style == "subtle_reverb":
        filter_expr = (
            f"[0:a]aecho=0.8:0.6:40:0.2,afade=t=in:st=0:d=0.3,afade=t=out:st={duration_seconds - 0.8}:d=0.8,volume=1.0[a]"
        )
    else:
        filter_expr = (
            f"[0:a]afade=t=in:st=0:d=0.3,afade=t=out:st={duration_seconds - 0.8}:d=0.8,volume=1.05[a]"
        )

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(offset),
        "-t", str(duration_seconds + 1.0),
        "-i", str(input_audio),
        "-filter_complex", filter_expr,
        "-map", "[a]",
        "-t", str(duration_seconds),
        "-c:a", "aac",
        "-b:a", "192k",
        "-ac", "2",
        str(output_audio)
    ]

    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return output_audio
