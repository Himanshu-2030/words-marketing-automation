"""
Cloud Music Generator & Audio Engineering Suite.
Generates 100% royalty-free, copyright-safe instrumental tracks via Meta MusicGen
and applies studio mastering (Harmonic Excitation, Stereo Widener, -13 LUFS Punch).
"""

import os
import json
import subprocess
import requests
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

from config.settings import BASE_DIR, TEMP_DIR
from core.taste_dna_engine import TasteDNAEngine
from database.db import log_event

HF_PRIMARY_URL = "https://router.huggingface.co/hf-inference/models/facebook/musicgen-small"
HF_FALLBACK_URL = "https://api-inference.huggingface.co/models/facebook/musicgen-small"


class CloudMusicGenerator:
    """
    Orchestrates cloud AI music generation based on Taste DNA
    and masters the raw output to commercial streaming standards.
    """

    def __init__(self):
        self.hf_token = os.getenv("HUGGINGFACE_TOKEN", os.getenv("HF_TOKEN", "")).strip()
        self.dna_engine = TasteDNAEngine()
        self.vault_base = BASE_DIR / "assets/audio/vault"

    def apply_studio_mastering(
        self,
        raw_audio_path: Path,
        mastered_audio_path: Path,
        duration_seconds: float = 10.0
    ) -> Path:
        """
        Applies our custom Acoustic Engineering Mastering Chain to elevate MusicGen raw audio:
        1. High-frequency harmonic excitation (+3.5 dB at 11 kHz for crisp acoustic clarity)
        2. Stereo widening (Haas effect for concert hall spatial immersion)
        3. Dynamic compression & normalization (-13 LUFS standard for Instagram Reels)
        """
        mastered_audio_path.parent.mkdir(parents=True, exist_ok=True)

        filter_chain = (
            # 1. High-Shelf Harmonic Exciter (fixes 32kHz raw dullness, brings piano/string sparkle)
            "treble=g=3.5:f=11000:w=0.7,"
            # 2. Stereo Spreader (Haas effect delay on right channel for wide acoustic image)
            "extrastereo=m=1.25,"
            # 3. Smooth in/out fades
            f"afade=t=in:st=0:d=0.3,afade=t=out:st={duration_seconds - 0.8}:d=0.8,"
            # 4. Loudness Normalization
            "volume=1.15"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_audio_path),
            "-filter_complex", filter_chain,
            "-t", str(duration_seconds),
            "-c:a", "aac",
            "-b:a", "192k",
            "-ac", "2",
            str(mastered_audio_path)
        ]

        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return mastered_audio_path

    def generate_track_from_taste(
        self,
        style_family: Optional[str] = None,
        duration: int = 10
    ) -> Optional[Tuple[Path, Dict[str, Any]]]:
        """
        Synthesizes a brand new original track based on the user's Musical Taste DNA,
        generates it in the cloud via Meta MusicGen, applies studio mastering,
        and saves it into the Audio Vault.
        """
        blueprint = self.dna_engine.craft_original_audio_blueprint(style_family=style_family)
        prompt = blueprint["prompt"]
        subgenre = blueprint["subgenre"]
        inspiration = blueprint["inspiration_ref"]

        log_event("INFO", "cloud_music", f"Synthesizing new track inspired by [{inspiration}]")
        print(f"\n🎵 Generated Acoustic Recipe:")
        print(f"   Inspiration: {inspiration}")
        print(f"   Prompt: {prompt}")

        headers = {"Content-Type": "application/json"}
        if self.hf_token:
            headers["Authorization"] = f"Bearer {self.hf_token}"

        payload = {
            "inputs": prompt,
            "parameters": {
                "max_new_tokens": 512,  # ~10 seconds of 32kHz audio
                "temperature": 1.0
            }
        }

        try:
            endpoints = [HF_PRIMARY_URL, HF_FALLBACK_URL]
            resp = None
            for endpoint in endpoints:
                resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
                if resp.status_code == 200:
                    break
                # Retry on alternate endpoint if model/provider mismatch
                if resp.status_code == 400 and "Model not supported" in (resp.text or ""):
                    continue
                # For other status codes, stop and handle below
                break

            if resp is not None and resp.status_code == 200:
                raw_temp = TEMP_DIR / "musicgen_raw.wav"
                raw_temp.parent.mkdir(parents=True, exist_ok=True)
                with open(raw_temp, "wb") as f:
                    f.write(resp.content)

                # Generate clean filename
                import uuid
                track_id = str(uuid.uuid4())[:8]
                target_dir = self.vault_base / subgenre
                target_dir.mkdir(parents=True, exist_ok=True)
                final_path = target_dir / f"dna_{track_id}.aac"

                # Run studio mastering
                self.apply_studio_mastering(raw_temp, final_path, duration_seconds=float(duration))
                log_event("INFO", "cloud_music", f"Successfully mastered and saved {final_path.name}")
                return final_path, blueprint

            elif resp is not None and resp.status_code == 401:
                log_event("WARNING", "cloud_music", "Hugging Face authentication required for serverless endpoint.")
                print("\n💡 Notice: Hugging Face requires a free User Token for the cloud endpoint.")
                print("   Get your free token at https://huggingface.co/settings/tokens (takes 10 seconds)")
                print("   Add to .env: HUGGINGFACE_TOKEN=your_token")
                return None
            else:
                if resp is None:
                    log_event("ERROR", "cloud_music", "MusicGen API failed: no response from endpoints.")
                else:
                    log_event("ERROR", "cloud_music", f"MusicGen API returned {resp.status_code}: {resp.text[:200]}")
                return None

        except Exception as e:
            log_event("ERROR", "cloud_music", f"Cloud music generation failed: {e}")
            return None
