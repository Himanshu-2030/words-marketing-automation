"""
Pattern-Based Procedural Music Composer for Words.
Synthesizes original, studio-mastered neoclassical felt-piano + warm analog pad
compositions using curated harmonic progressions, arpeggio patterns, and FFmpeg
spatial mastering. Every composition is unique, royalty-free, and seamlessly loopable.
"""

import random
import subprocess
import wave
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from scipy.signal import butter, lfilter

from config.settings import BASE_DIR, TEMP_DIR
from database.db import log_event

SAMPLE_RATE = 44100

# MIDI note -> Frequency (Hz)
def midi_to_freq(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


# Curated emotional chord progressions (each chord is a list of MIDI notes)
PROGRESSIONS: Dict[str, List[List[int]]] = {
    "nostalgic_am": [
        [45, 52, 57, 60, 64],  # Am
        [41, 48, 53, 57, 60],  # F
        [48, 55, 60, 64, 67],  # C
        [43, 50, 55, 59, 62],  # G
    ],
    "midnight_dm": [
        [50, 57, 62, 65, 69],  # Dm
        [46, 53, 58, 62, 65],  # Bb
        [41, 48, 53, 57, 60],  # F
        [48, 55, 60, 64, 67],  # C
    ],
    "golden_em": [
        [40, 47, 52, 55, 59],  # Em
        [48, 55, 60, 64, 67],  # C
        [43, 50, 55, 59, 62],  # G
        [50, 57, 62, 66, 69],  # D
    ],
    "quiet_clarity": [
        [41, 48, 53, 57, 64],  # Fmaj7
        [43, 50, 55, 59, 64],  # G6
        [40, 47, 52, 55, 62],  # Em7
        [45, 52, 57, 60, 67],  # Am7
    ],
    "deep_focus_cm": [
        [48, 55, 60, 63, 67],  # Cm
        [44, 51, 56, 60, 63],  # Ab
        [39, 46, 51, 55, 58],  # Eb
        [46, 53, 58, 62, 65],  # Bb
    ],
    "drifting_hope": [
        [46, 53, 58, 62, 69],  # Bbmaj7
        [48, 55, 60, 64, 67],  # C
        [50, 57, 62, 65, 72],  # Dm7
        [45, 52, 57, 60, 67],  # Am7
    ],
}

# Arpeggio / Rhythmic Patterns (indices into chord notes, or None for rest)
ARP_PATTERNS: Dict[str, List[int]] = {
    "broken_waves": [0, 2, 3, 4, 3, 2, 1, 3],
    "falling_rain": [0, 4, 3, 2, 4, 3, 1, 2],
    "rising_hope": [0, 1, 2, 3, 4, 2, 3, 4],
    "gentle_pulse": [0, 2, 4, 2, 1, 3, 4, 3],
    "minimal_echo": [0, 3, 4, 2, 0, 4, 3, 1],
}


def _felt_piano_note(freq: float, duration: float, velocity: float = 0.7) -> np.ndarray:
    """Synthesizes a warm felt-piano note with soft harmonics and natural decay."""
    n_samples = int(SAMPLE_RATE * duration)
    t = np.linspace(0.0, duration, n_samples, endpoint=False)

    # Soft hammer attack (12ms) + natural exponential string decay
    attack = np.minimum(1.0, t / 0.012)
    env1 = np.exp(-t * 1.45)
    env2 = np.exp(-t * 2.6)
    env3 = np.exp(-t * 4.2)

    # Felt piano harmonic profile (warm fundamental, gentle upper partials)
    sig = (
        1.00 * np.sin(2.0 * np.pi * freq * t) * env1
        + 0.34 * np.sin(2.0 * np.pi * (freq * 2.001) * t) * env2
        + 0.12 * np.sin(2.0 * np.pi * (freq * 3.002) * t) * env3
        + 0.04 * np.sin(2.0 * np.pi * (freq * 4.0) * t) * np.exp(-t * 6.0)
    )

    return sig * attack * velocity


def _warm_pad_chord(freqs: List[float], duration: float) -> Tuple[np.ndarray, np.ndarray]:
    """Synthesizes a lush detuned stereo analog pad for harmonic depth."""
    n_samples = int(SAMPLE_RATE * duration)
    t = np.linspace(0.0, duration, n_samples, endpoint=False)

    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)

    # Slow swell envelope
    swell = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.7

    for f in freqs[:3]:  # Root, fifth, octave
        left += 0.5 * np.sin(2.0 * np.pi * (f * 0.997) * t) + 0.2 * np.sin(2.0 * np.pi * (f * 2.0) * t)
        right += 0.5 * np.sin(2.0 * np.pi * (f * 1.003) * t) + 0.2 * np.sin(2.0 * np.pi * (f * 2.002) * t)

    # Gentle lowpass warmth
    b, a = butter(2, 950.0 / (0.5 * SAMPLE_RATE), btype="low")
    left = lfilter(b, a, left) * swell * 0.22
    right = lfilter(b, a, right) * swell * 0.22
    return left, right


def compose_pattern_track(
    output_aac: Path,
    duration_seconds: float = 10.0,
    seed: int = None,
    progression_name: str = None,
    pattern_name: str = None,
) -> Tuple[Path, dict]:
    """
    Composes an original pattern-based neoclassical/ambient track and masters it via FFmpeg.
    Returns (output_aac_path, metadata_dict).
    """
    rng = random.Random(seed)
    prog_key = progression_name or rng.choice(list(PROGRESSIONS.keys()))
    pat_key = pattern_name or rng.choice(list(ARP_PATTERNS.keys()))
    transpose = rng.choice([-3, -2, 0, 2, 3, 5])

    chords = PROGRESSIONS[prog_key]
    pattern = ARP_PATTERNS[pat_key]

    total_samples = int(SAMPLE_RATE * duration_seconds)
    left = np.zeros(total_samples, dtype=np.float64)
    right = np.zeros(total_samples, dtype=np.float64)

    chord_dur = duration_seconds / len(chords)
    step_dur = chord_dur / len(pattern)
    note_ring = min(3.2, chord_dur * 1.15)

    for c_idx, chord in enumerate(chords):
        c_start = c_idx * chord_dur
        transposed = [n + transpose for n in chord]
        pad_freqs = [midi_to_freq(n) for n in transposed[:3]]

        # 1. Warm stereo pad under each chord
        p_l, p_r = _warm_pad_chord(pad_freqs, chord_dur)
        s0 = int(c_start * SAMPLE_RATE)
        s1 = min(total_samples, s0 + len(p_l))
        left[s0:s1] += p_l[: s1 - s0]
        right[s0:s1] += p_r[: s1 - s0]

        # 2. Felt piano arpeggio steps with human timing & stereo spread
        for p_idx, note_slot in enumerate(pattern):
            midi_note = transposed[note_slot % len(transposed)]
            # Occasional octave shimmer on high notes
            if p_idx in (3, 6) and rng.random() < 0.35:
                midi_note += 12

            freq = midi_to_freq(midi_note)
            vel = rng.uniform(0.48, 0.76) * (1.15 if p_idx == 0 else 0.92)
            jitter = rng.uniform(-0.012, 0.012)
            t_start = max(0.0, c_start + p_idx * step_dur + jitter)

            note_wave = _felt_piano_note(freq, note_ring, velocity=vel)
            # Stereo panning based on pitch (low left-center, high right-center)
            pan = np.clip((midi_note - 55) / 28.0, -0.45, 0.45)
            pan_l = np.cos((pan + 0.5) * np.pi * 0.5)
            pan_r = np.sin((pan + 0.5) * np.pi * 0.5)

            n0 = int(t_start * SAMPLE_RATE)
            n1 = min(total_samples, n0 + len(note_wave))
            if n1 > n0:
                seg = note_wave[: n1 - n0]
                left[n0:n1] += seg * pan_l
                right[n0:n1] += seg * pan_r

    # 3. Ultra-subtle organic room air (-46 dB)
    air = rng.random()
    noise_l = np.random.normal(0, 0.0025, total_samples)
    noise_r = np.random.normal(0, 0.0025, total_samples)
    b_air, a_air = butter(1, 1800.0 / (0.5 * SAMPLE_RATE), btype="low")
    left += lfilter(b_air, a_air, noise_l)
    right += lfilter(b_air, a_air, noise_r)

    # Normalize raw mix before FFmpeg studio mastering
    peak = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-6)
    left = (left / peak) * 0.85
    right = (right / peak) * 0.85

    stereo = np.column_stack([left, right])
    pcm16 = np.int16(np.clip(stereo, -1.0, 1.0) * 32767)

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    temp_wav = TEMP_DIR / f"{output_aac.stem}_raw.wav"
    with wave.open(str(temp_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())

    # 4. Studio Mastering via FFmpeg: lush room reverb + warm EQ + loudnorm + smooth qsin loop fades
    fade_out_st = max(0.5, duration_seconds - 0.90)
    filter_expr = (
        "aecho=0.75:0.65:65|115:0.24|0.16,"
        "highpass=f=35,lowpass=f=13000,"
        "equalizer=f=150:t=q:w=1.0:g=1.6,"
        "loudnorm=I=-16:TP=-1.5:LRA=11,"
        "afade=t=in:st=0:d=0.90:curve=qsin,"
        f"afade=t=out:st={fade_out_st:.2f}:d=0.90:curve=qsin"
    )

    output_aac.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(temp_wav),
        "-af", filter_expr,
        "-t", f"{duration_seconds:.2f}",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ac", "2",
        str(output_aac),
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    temp_wav.unlink(missing_ok=True)

    meta = {
        "progression": prog_key,
        "pattern": pat_key,
        "transpose": transpose,
        "air": round(air, 2),
    }
    log_event("INFO", "music_generator", f"Composed {output_aac.name} ({prog_key} / {pat_key})")
    return output_aac, meta
