"""
Musical DNA Deconstruction & Taste Engine for Words & Thoughtful Tone.
Learns from the user's favorite tracks and generates original, de-novo
acoustic recipes that capture the exact emotional DNA (neoclassical piano,
soaring cinematic strings, soulful melancholic acoustic) without copying.
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional

from config.settings import BASE_DIR
from database.db import log_event

TASTE_PROFILE_PATH = BASE_DIR / "data/taste_dna_profile.json"


# Default pre-seeded core taste inspirations
DEFAULT_SEEDS = [
    {
        "title": "ICARUS",
        "artist": "Tony Ann",
        "genre": "Neoclassical Piano",
        "tempo": "112 BPM",
        "key": "D minor",
        "dna": {
            "lead_instrument": "Concert Grand Piano (Steinway Model D)",
            "technique": "Rapid 16th-note arpeggiated broken chords, dynamic velocity accents, rolling left-hand octaves",
            "emotion": "Melancholic urgency, soaring ambition, poignant resolution",
            "acoustics": "Slightly wet hall reverb, intimate close-mic key strike texture, high dynamic range"
        }
    },
    {
        "title": "Arrival of the Birds",
        "artist": "The Cinematic Orchestra / Prague Philharmonic",
        "genre": "Cinematic Strings",
        "tempo": "76 BPM",
        "key": "G minor / B flat major",
        "dna": {
            "lead_instrument": "Orchestral String Section (Violins, Violas, Deep Cellos)",
            "technique": "Slow hypnotic ostinato crescendo, cascading overlapping string layers, dramatic emotional swell",
            "emotion": "Transcendent wonder, bittersweet triumph, goosebump-inducing awe",
            "acoustics": "Vast cathedral concert hall, expansive stereo width, soaring acoustic tail"
        }
    },
    {
        "title": "RAIN",
        "artist": "Tony Ann",
        "genre": "Neoclassical Piano",
        "tempo": "88 BPM",
        "key": "F minor",
        "dna": {
            "lead_instrument": "Upright Felt Piano with subtle mechanical dampening",
            "technique": "Gentle cascading arpeggios mimicking water droplets, sustained pedal wash, tender rubato phrasing",
            "emotion": "Quiet late-night introspection, therapeutic solace, gentle melancholy",
            "acoustics": "Intimate studio room, soft felt damper texture, gentle high-end presence"
        }
    },
    {
        "title": "One Last Time",
        "artist": "Jurrivh",
        "genre": "Emotional Minimalist Piano",
        "tempo": "80 BPM",
        "key": "A minor",
        "dna": {
            "lead_instrument": "Warm Grand Piano",
            "technique": "Sparse minor chord voicings, long sustaining bass roots, delicate upper-register melody",
            "emotion": "Deep nostalgia, letting go, acceptance of impermanence",
            "acoustics": "Spacious ambient reverb, subtle analog tape saturation, warm mid-range"
        }
    },
    {
        "title": "Ishq",
        "artist": "Faheem Abdullah, Rauhan Malik, Amir Ameer",
        "genre": "Soulful Melancholic Acoustic",
        "tempo": "84 BPM",
        "key": "E minor",
        "dna": {
            "lead_instrument": "Fingerstyle Acoustic Guitar & Subtle Atmospheric Pad",
            "technique": "Intricate fingerpicking, gentle bass hammer-ons, emotive pauses, soulful melodic contour",
            "emotion": "Timeless longing, raw devotion, grounding peace",
            "acoustics": "Organic wooden guitar resonance, natural stereo separation, warm room warmth"
        }
    },
    {
        "title": "Dil Kyun Yeh Mera",
        "artist": "K.K.",
        "genre": "Nostalgic Acoustic Indie",
        "tempo": "92 BPM",
        "key": "C major / A minor",
        "dna": {
            "lead_instrument": "Nylon & Steel String Acoustic Guitar with gentle ambient warmth",
            "technique": "Syncopated rhythmic fingerpicking, emotive chord transitions, poignant melodic cadence",
            "emotion": "Vulnerable nostalgia, tender optimism, bittersweet reflection",
            "acoustics": "Crisp acoustic transients, wide stereo image, warm vintage console warmth"
        }
    }
]


class TasteDNAEngine:
    """
    Learns the user's acoustic preferences, maintains the musical taste database,
    and extrapolates infinite original music generation recipes.
    """

    def __init__(self):
        self.profile_path = TASTE_PROFILE_PATH
        self._ensure_profile_exists()

    def _ensure_profile_exists(self):
        """Initializes the taste profile JSON with the user's verified core inspirations."""
        if not self.profile_path.exists():
            self.profile_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.profile_path, "w", encoding="utf-8") as f:
                json.dump({"seeds": DEFAULT_SEEDS, "custom_tracks": []}, f, indent=2)

    def load_profile(self) -> Dict[str, Any]:
        """Loads all seed tracks and user-added custom references."""
        try:
            with open(self.profile_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"seeds": DEFAULT_SEEDS, "custom_tracks": []}

    def add_user_inspiration(
        self,
        title: str,
        artist: str,
        genre: str = "Neoclassical Instrumental",
        key_elements: str = "Emotive, cinematic, deep reflection"
    ) -> Dict[str, Any]:
        """Adds a new favorite track to the Taste DNA engine."""
        profile = self.load_profile()
        new_entry = {
            "title": title.strip(),
            "artist": artist.strip(),
            "genre": genre.strip(),
            "dna": {
                "user_notes": key_elements,
                "synthesized_style": f"Inspired by the melodic weight and acoustic texture of {artist}"
            }
        }
        profile["custom_tracks"].append(new_entry)
        with open(self.profile_path, "w", encoding="utf-8") as f:
            json.dump(profile, f, indent=2)
        log_event("INFO", "taste_dna", f"Added user musical inspiration: {title} by {artist}")
        return new_entry

    def craft_original_audio_blueprint(self, style_family: Optional[str] = None) -> Dict[str, Any]:
        """
        Extrapolates a brand-new, 100% original de-novo acoustic recipe that captures
        the emotional gravity and texture of the user's taste.
        Returns prompt and engineering parameters for Meta MusicGen.
        """
        import random
        profile = self.load_profile()
        all_inspirations = profile.get("seeds", []) + profile.get("custom_tracks", [])

        if not all_inspirations:
            all_inspirations = DEFAULT_SEEDS

        chosen_ref = random.choice(all_inspirations)
        ref_genre = chosen_ref.get("genre", "Neoclassical Piano")

        # Synthesize de-novo prompts tailored for MusicGen
        if "Piano" in ref_genre or "Tony Ann" in chosen_ref.get("artist", "") or "Jurrivh" in chosen_ref.get("artist", ""):
            keys = ["D minor", "A minor", "F minor", "E minor", "C minor"]
            selected_key = random.choice(keys)
            bpms = ["96 BPM", "104 BPM", "112 BPM", "88 BPM"]
            selected_bpm = random.choice(bpms)
            
            prompt = (
                f"Solo concert grand piano, rapid emotional arpeggios, neoclassical minimalist aesthetic, "
                f"in {selected_key}, {selected_bpm}, cascading minor chord progression, poignant dynamic build, "
                f"Abbey Road studio acoustics, recorded on Neumann U87, intimate key strikes, pristine 24-bit audio, no drums, no vocals"
            )
            subgenre = "neoclassical_piano"

        elif "Strings" in ref_genre or "Orchestra" in chosen_ref.get("artist", "") or "Birds" in chosen_ref.get("title", ""):
            prompt = (
                "Cinematic orchestral strings crescendo, sweeping violins and deep resonant cellos, "
                "hypnotic emotional ostinato, building dramatic intensity, soaring neoclassical climax, "
                "vast concert hall acoustics, rich stereo depth, Hans Zimmer and Max Richter style, pristine audio, no drums, no vocals"
            )
            subgenre = "ambient_strings"

        else:
            # Soulful Acoustic (Ishq / KK style)
            prompt = (
                "Warm fingerstyle acoustic guitar, slow melancholic melodic progression, soulful nostalgic Indian indie acoustic mood, "
                "gentle ambient atmospheric pad, intimate wooden resonance, tender emotional rubato phrasing, "
                "pristine studio recording, wide stereo field, no drums, no vocals"
            )
            subgenre = "soulful_acoustic"

        return {
            "prompt": prompt,
            "subgenre": subgenre,
            "inspiration_ref": f"{chosen_ref.get('title')} ({chosen_ref.get('artist')})",
            "mastering_profile": "harmonic_enhanced"
        }
