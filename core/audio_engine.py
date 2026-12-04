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
import re
import subprocess
from pathlib import Path
from typing import Optional, List, Tuple

from config.settings import BASE_DIR, TEMP_DIR, GOOGLE_DRIVE_AUDIO_FOLDER_ID
from database.db import log_event

VAULT_DIR = BASE_DIR / "assets/audio/vault"
RECENT_TRACKS_FILE = BASE_DIR / "data/audio_recent_tracks.txt"
APPROVED_TRACKS_FILE = BASE_DIR / "data/audio_approved_tracks.txt"
MIN_LOCAL_TRACKS_BEFORE_SYNC = 12
RECENT_TRACK_WINDOW = 20
PREFERRED_TONE_KEYWORDS = {
    "piano", "cinematic", "ambient", "golden", "hope", "warm", "dream", "melody",
    "neoclassical", "orchestra", "nocturne", "satie", "chopin", "birds", "soft"
}
AVOID_HEAVY_MOOD_KEYWORDS = {
    "aggressive", "hard", "drill", "phonk", "rage", "distorted", "horror", "metal"
}
AVOID_LOW_ENERGY_KEYWORDS = {
    "ambient", "rain", "sleep", "drone", "lofi", "slowcore", "empty", "thin", "pad_only"
}
FORWARD_MOTION_KEYWORDS = {
    "dna_", "ai_dna", "master", "uplift", "pulse", "drive", "modern", "cinematic"
}
SLOW_INTROSPECTIVE_KEYWORDS = {"gnoss", "gymno", "slowcore", "sleep", "rain"}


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


def _read_recent_track_names() -> List[str]:
    if not RECENT_TRACKS_FILE.exists():
        return []
    try:
        names = [line.strip() for line in RECENT_TRACKS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
        return names[-RECENT_TRACK_WINDOW:]
    except Exception:
        return []


def _write_recent_track_names(names: List[str]) -> None:
    RECENT_TRACKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    RECENT_TRACKS_FILE.write_text("\n".join(names[-RECENT_TRACK_WINDOW:]), encoding="utf-8")


def _read_approved_track_names() -> List[str]:
    if not APPROVED_TRACKS_FILE.exists():
        return []
    try:
        return [line.strip() for line in APPROVED_TRACKS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    except Exception:
        return []


def register_used_track(track_path: Path) -> None:
    """Stores recently used tracks to reduce back-to-back repetition."""
    try:
        history = _read_recent_track_names()
        history.append(track_path.name)
        _write_recent_track_names(history)
    except Exception as e:
        log_event("WARNING", "audio_engine", f"Could not persist recent track history: {e}")


def choose_audio_style() -> str:
    """
    Chooses a mastering profile with weighted variety:
    - normal: clean/premium default
    - subtle_reverb: cinematic depth
    - slowed_reverb: occasional moody variant
    """
    styles = ["normal", "subtle_reverb", "slowed_reverb"]
    weights = [0.55, 0.25, 0.20]
    return random.choices(styles, weights=weights, k=1)[0]


def _track_tone_score(track: Path) -> int:
    """
    Heuristic tone scoring from filename:
    prefer melodic/cinematic/warm tags and avoid aggressive/dark-heavy tags.
    """
    name = track.stem.lower()
    score = 1
    score += sum(2 for k in PREFERRED_TONE_KEYWORDS if k in name)
    score -= sum(2 for k in AVOID_HEAVY_MOOD_KEYWORDS if k in name)
    score -= sum(2 for k in AVOID_LOW_ENERGY_KEYWORDS if k in name)
    score += sum(3 for k in FORWARD_MOTION_KEYWORDS if k in name)
    score -= sum(2 for k in SLOW_INTROSPECTIVE_KEYWORDS if k in name)
    if "slowed_reverb" in name:
        score -= 3
    if "normal" in name:
        score += 1
    parent = track.parent.name.lower()
    if "neoclassical_piano" in parent:
        score += 2
    if "expanded" in parent:
        score -= 1
    return max(1, score)


def _extract_db_value(text: str, key: str) -> Optional[float]:
    # Example line: "mean_volume: -23.1 dB"
    m = re.search(rf"{re.escape(key)}\s*:\s*(-?\d+(\.\d+)?)\s*dB", text)
    return float(m.group(1)) if m else None


def _probe_segment_loudness(input_audio: Path, offset: float, duration: float) -> float:
    """
    Returns segment loudness proxy in dB (higher/less negative means fuller/louder).
    """
    try:
        cmd = [
            "ffmpeg", "-v", "error",
            "-ss", f"{offset:.2f}",
            "-t", f"{duration:.2f}",
            "-i", str(input_audio),
            "-af", "volumedetect",
            "-f", "null", "-"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        out = (res.stdout or "") + "\n" + (res.stderr or "")
        mean_db = _extract_db_value(out, "mean_volume")
        return mean_db if mean_db is not None else -60.0
    except Exception:
        return -60.0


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
    if len(all_tracks) < MIN_LOCAL_TRACKS_BEFORE_SYNC:
        synced_tracks = sync_audio_vault_from_drive()
        if synced_tracks:
            all_tracks = get_all_vault_tracks()

    if not all_tracks:
        return None

    approved_names = set(_read_approved_track_names())
    if approved_names:
        approved_pool = [t for t in all_tracks if t.name in approved_names]
        if approved_pool:
            all_tracks = approved_pool

    recent_names = set(_read_recent_track_names())
    fresh_pool = [t for t in all_tracks if t.name not in recent_names]
    pool = fresh_pool if fresh_pool else all_tracks
    weights = [_track_tone_score(t) for t in pool]
    return random.choices(pool, weights=weights, k=1)[0]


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

    # Check track duration and pick a musically fuller segment (avoid weak intros)
    offset = start_offset_seconds
    track_dur = 0.0
    try:
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_audio)
        ]
        res = subprocess.run(probe_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        track_dur = float(res.stdout.strip())
    except Exception:
        track_dur = 0.0

    if track_dur > duration_seconds + 1.0:
        max_start = max(0.0, track_dur - duration_seconds - 0.2)
        candidates = [
            0.0,
            max_start * 0.20,
            max_start * 0.40,
            max_start * 0.60,
            max_start * 0.80
        ]
        scored = [(_probe_segment_loudness(input_audio, c, duration_seconds), c) for c in candidates]
        best = max(scored, key=lambda x: x[0])
        offset = best[1]
    elif track_dur <= duration_seconds + offset:
        offset = 0.0

    base_master_chain = (
        "highpass=f=35,"
        "lowpass=f=14500,"
        "equalizer=f=140:t=q:w=1.0:g=2.2,"
        "equalizer=f=3200:t=q:w=1.0:g=1.6,"
        "acompressor=threshold=-20dB:ratio=3:attack=8:release=140:makeup=5,"
        "dynaudnorm=f=200:g=13:p=0.9:m=8,"
        "alimiter=limit=0.96"
    )

    if style == "slowed_reverb":
        filter_expr = (
            "[0:a]asetrate=44100*0.94,aresample=44100,"
            "aecho=0.7:0.65:80|130:0.25|0.18,"
            f"{base_master_chain},"
            f"afade=t=in:st=0:d=0.18,afade=t=out:st={duration_seconds - 0.55}:d=0.55[a]"
        )
    elif style == "subtle_reverb":
        filter_expr = (
            f"[0:a]aecho=0.7:0.55:45:0.14,"
            f"{base_master_chain},"
            f"afade=t=in:st=0:d=0.18,afade=t=out:st={duration_seconds - 0.55}:d=0.55[a]"
        )
    else:
        filter_expr = (
            f"[0:a]{base_master_chain},"
            f"afade=t=in:st=0:d=0.16,afade=t=out:st={duration_seconds - 0.5}:d=0.5[a]"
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
