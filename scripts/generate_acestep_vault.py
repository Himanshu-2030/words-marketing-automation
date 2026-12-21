#!/usr/bin/env python3
"""
ACE-Step 1.5 Combinatorial Music Studio for Words.
Generates diverse, Suno-class, royalty-free tracks on Apple Silicon (MPS + MLX),
masters them to -16 LUFS with smooth qsin loop fades, and uploads to Google Drive.

Usage:
  # Render 5 new theme preview WAVs in data/ace_step_samples/ for listening:
  /Users/himanshunirmalkar/ai-models/ACE-Step-1.5/.venv/bin/python scripts/generate_acestep_vault.py --preview

  # Generate, master, and upload N unique tracks to Google Drive Words_Audio_Vault:
  /Users/himanshunirmalkar/ai-models/ACE-Step-1.5/.venv/bin/python scripts/generate_acestep_vault.py --count 20
"""

import argparse
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List

os.environ.pop("http_proxy", None)
os.environ.pop("https_proxy", None)
os.environ.pop("HTTP_PROXY", None)
os.environ.pop("HTTPS_PROXY", None)
os.environ.pop("ALL_PROXY", None)

BASE_DIR = Path(__file__).resolve().parent.parent
ACESTEP_ROOT = Path("/Users/himanshunirmalkar/ai-models/ACE-Step-1.5")

sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(ACESTEP_ROOT))

try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    logger = logging.getLogger("acestep_vault")

# 8 Distinct Core Genres for Words Reels
GENRE_BLUEPRINTS: List[Dict] = [
    {
        "id": "neoclassical_piano",
        "caption_base": "Emotional neoclassical solo felt piano with warm cinematic cello swell, delicate expressive melody, intimate studio recording",
        "bpm_range": (66, 76),
    },
    {
        "id": "cinematic_ambient_pop",
        "caption_base": "Modern cinematic ambient pop instrumental, warm analog synth pads, crisp emotional piano arpeggio, subtle deep sub bass",
        "bpm_range": (80, 92),
    },
    {
        "id": "viral_lofi_chill",
        "caption_base": "Warm nostalgic lo-fi chillhop instrumental, mellow Rhodes electric piano chords, soft crisp snare beat, deep warm bassline",
        "bpm_range": (74, 84),
    },
    {
        "id": "indie_acoustic",
        "caption_base": "Intimate indie acoustic fingerstyle guitar with warm harmonic swells, subtle brushed percussion, organic wooden room resonance, studio master",
        "bpm_range": (72, 86),
    },
    {
        "id": "deep_cinematic_strings",
        "caption_base": "Minimalist epic cinematic strings ensemble with deep warm cello ostinato, atmospheric sub bass swell, emotional rising tension, high fidelity",
        "bpm_range": (68, 82),
    },
    {
        "id": "ethereal_vocal_pad",
        "caption_base": "Ethereal dream-pop instrumental with lush wordless female ooh vocal pad, shimmering ambient guitar, warm analog synth, soft modern groove",
        "bpm_range": (78, 90),
    },
    {
        "id": "midnight_jazz_trio",
        "caption_base": "Smooth midnight jazz trio instrumental, warm Rhodes and upright acoustic bass, delicate brushed drums, late-night smoky lounge warmth",
        "bpm_range": (70, 82),
    },
    {
        "id": "golden_hour_electronic",
        "caption_base": "Uplifting golden-hour indie electronic instrumental, warm analog Juno synth arpeggio, punchy mellow kick, lush atmospheric chords",
        "bpm_range": (92, 104),
    },
]

MOODS = [
    "stoic quiet confidence",
    "late-night peaceful reflection",
    "hopeful emotional rise",
    "bittersweet warm nostalgia",
    "deep calm focus",
    "serene morning clarity",
]

KEYS = [
    "C minor", "D minor", "E minor", "F minor", "G minor", "A minor",
    "Bb major", "Eb major", "G major", "F major", "C major", "D major",
]

TEXTURES = [
    "rich analog warmth, wide stereo field",
    "subtle tape saturation, intimate close-mic clarity",
    "lush cathedral room reverb, crisp high-end air",
    "deep sub-bass foundation, clean modern mix",
]


def build_prompt(genre_idx: int, rng: random.Random) -> Dict:
    g = GENRE_BLUEPRINTS[genre_idx % len(GENRE_BLUEPRINTS)]
    mood = rng.choice(MOODS)
    key = rng.choice(KEYS)
    texture = rng.choice(TEXTURES)
    bpm = rng.randint(*g["bpm_range"])
    caption = f"{g['caption_base']}, {mood}, {texture}, instrumental"
    return {
        "genre_id": g["id"],
        "caption": caption,
        "keyscale": key,
        "bpm": bpm,
    }


def master_wav_to_aac(wav_path: Path, aac_path: Path, clip_duration: float = 10.0) -> Path:
    """Masters a generated WAV into a loopable -16 LUFS 10s AAC track (starting at 2.0s to skip cold start)."""
    aac_path.parent.mkdir(parents=True, exist_ok=True)
    fade_out_st = max(0.5, clip_duration - 0.90)
    filter_expr = (
        "highpass=f=35,"
        "lowpass=f=15500,"
        "loudnorm=I=-16:TP=-1.5:LRA=11,"
        "afade=t=in:st=0:d=0.90:curve=qsin,"
        f"afade=t=out:st={fade_out_st:.2f}:d=0.90:curve=qsin"
    )
    cmd = [
        "ffmpeg", "-y",
        "-ss", "2.0",
        "-t", f"{clip_duration + 0.5:.2f}",
        "-i", str(wav_path),
        "-af", filter_expr,
        "-t", f"{clip_duration:.2f}",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ac", "2",
        str(aac_path),
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return aac_path


def init_dit():
    from acestep.handler import AceStepHandler

    logger.info("Loading ACE-Step 1.5 DiT (turbo) on Apple Silicon (low-RAM mode)...")
    dit = AceStepHandler()
    msg, ok = dit.initialize_service(
        project_root=str(ACESTEP_ROOT),
        config_path="acestep-v15-turbo",
        device="auto",
        offload_to_cpu=True,
    )
    if not ok:
        raise RuntimeError(f"ACE-Step init failed: {msg}")
    return dit


def generate_one(dit, prompt_cfg: Dict, save_dir: Path, filename_stem: str, duration: int = 15, seed: int = -1) -> Path:
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    params = GenerationParams(
        task_type="text2music",
        thinking=False,
        caption=prompt_cfg["caption"],
        lyrics="[Instrumental]",
        bpm=prompt_cfg["bpm"],
        keyscale=prompt_cfg["keyscale"],
        vocal_language="en",
        duration=duration,
        inference_steps=8,
        guidance_scale=1.0,
        seed=seed,
    )
    config = GenerationConfig(batch_size=1, audio_format="wav")
    result = generate_music(dit, None, params=params, config=config, save_dir=str(save_dir))
    if not result.success or not result.audios:
        raise RuntimeError(f"Generation failed: {result.status_message}")

    src_path = Path(result.audios[0]["path"])
    out_wav = save_dir / f"{filename_stem}.wav"
    src_path.replace(out_wav)
    return out_wav


def run_preview(dit):
    samples_dir = BASE_DIR / "data/ace_step_samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2026)

    # Preview themes 4..8 (since 1..3 were already generated)
    preview_specs = [
        (3, "04_indie_acoustic_guitar", 78, "G major"),
        (4, "05_deep_cinematic_strings", 74, "D minor"),
        (5, "06_ethereal_vocal_pad", 84, "A minor"),
        (6, "07_midnight_jazz_rhodes", 76, "C minor"),
        (7, "08_golden_hour_electronic", 96, "F major"),
    ]
    for g_idx, name, bpm, key in preview_specs:
        cfg = build_prompt(g_idx, rng)
        cfg["bpm"] = bpm
        cfg["keyscale"] = key
        t0 = time.time()
        logger.info(f"Generating preview: {name} ({cfg['keyscale']}, {cfg['bpm']} BPM)...")
        wav = generate_one(dit, cfg, samples_dir, name, duration=15, seed=100 + g_idx)
        logger.info(f"Saved {wav.name} in {time.time() - t0:.1f}s")


def run_batch(dit, count: int):
    from config.settings import GOOGLE_DRIVE_AUDIO_FOLDER_ID
    from core.audio_engine import VAULT_DIR, _list_drive_audio_files
    from core.google_drive_storage import GoogleDriveStorage
    from googleapiclient.http import MediaFileUpload

    temp_wav_dir = BASE_DIR / "data/temp/acestep_wavs"
    temp_wav_dir.mkdir(parents=True, exist_ok=True)
    VAULT_DIR.mkdir(parents=True, exist_ok=True)

    storage = GoogleDriveStorage()
    service = storage.service
    folder_id = GOOGLE_DRIVE_AUDIO_FOLDER_ID
    existing_drive = {f["name"] for f in _list_drive_audio_files(service, folder_id)} if service and folder_id else set()

    rng = random.Random()
    timestamp = int(time.time())
    uploaded = 0

    for i in range(count):
        cfg = build_prompt(i, rng)
        stem = f"ace_{timestamp}_{i+1:03d}_{cfg['genre_id']}"
        aac_path = VAULT_DIR / f"{stem}.aac"
        t0 = time.time()
        logger.info(f"[{i+1}/{count}] Composing {stem} ({cfg['keyscale']}, {cfg['bpm']} BPM)...")
        wav_path = generate_one(dit, cfg, temp_wav_dir, stem, duration=15, seed=-1)
        master_wav_to_aac(wav_path, aac_path, clip_duration=10.0)
        wav_path.unlink(missing_ok=True)

        if service and folder_id and aac_path.name not in existing_drive:
            media = MediaFileUpload(str(aac_path), mimetype="audio/aac", resumable=False)
            service.files().create(body={"name": aac_path.name, "parents": [folder_id]}, media_body=media, fields="id").execute()
            uploaded += 1

        logger.info(f"  Done {aac_path.name} in {time.time() - t0:.1f}s (uploaded={uploaded})")


def main():
    parser = argparse.ArgumentParser(description="ACE-Step 1.5 Studio Generator for Words")
    parser.add_argument("--preview", action="store_true", help="Generate 5 additional theme preview WAVs")
    parser.add_argument("--count", type=int, default=10, help="Number of mastered AAC tracks to generate and upload")
    args = parser.parse_args()

    dit = init_dit()
    if args.preview:
        run_preview(dit)
    else:
        run_batch(dit, args.count)


if __name__ == "__main__":
    main()
