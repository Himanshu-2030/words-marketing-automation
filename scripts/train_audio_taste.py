#!/usr/bin/env python3
"""
CLI Tool: Train & Manage Your Musical Taste DNA.
Add your favorite reference tracks, view the learned acoustic DNA,
and generate original, copyright-free instrumental tracks via Meta MusicGen.
"""

import sys
import argparse
from pathlib import Path

# Add project root to path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.taste_dna_engine import TasteDNAEngine
from core.cloud_music_generator import CloudMusicGenerator


def print_banner():
    print("""
========================================================================
         WORDS & THOUGHTFUL TONE: MUSICAL TASTE DNA ENGINE
    Learn From Your Favorite Music • 100% Original AI Compositions
========================================================================
""")


def main():
    parser = argparse.ArgumentParser(description="Musical Taste DNA Trainer & Audio Generator.")
    parser.add_argument("--list", action="store_true", help="List all reference tracks currently training the algorithm")
    parser.add_argument("--add", type=str, help="Add a new favorite track title to the taste engine")
    parser.add_argument("--artist", type=str, default="Unknown", help="Artist name for the reference track")
    parser.add_argument("--genre", type=str, default="Neoclassical Instrumental", help="Genre or vibe")
    parser.add_argument("--notes", type=str, default="Deep emotion, captivating acoustic presence", help="Why you love it")
    parser.add_argument("--blueprint", action="store_true", help="Synthesize and preview an original AI music prompt blueprint")
    parser.add_argument("--generate", action="store_true", help="Generate a new mastered track in the cloud and save to vault")
    args = parser.parse_args()

    print_banner()
    engine = TasteDNAEngine()

    if args.add:
        entry = engine.add_user_inspiration(
            title=args.add,
            artist=args.artist,
            genre=args.genre,
            key_elements=args.notes
        )
        print(f"✅ Successfully added '{entry['title']}' by {entry['artist']} to your Taste DNA!")
        print("   The algorithm will now incorporate its musical structure into future compositions.")
        return

    if args.list or (not args.add and not args.blueprint and not args.generate):
        profile = engine.load_profile()
        seeds = profile.get("seeds", [])
        custom = profile.get("custom_tracks", [])
        print(f"🎧 Core Reference Tracks ({len(seeds)} pre-seeded):")
        for i, s in enumerate(seeds, 1):
            print(f"  [{i:02d}] \"{s['title']}\" by {s['artist']} ({s['genre']})")
            dna = s.get("dna", {})
            if "technique" in dna:
                print(f"       DNA: {dna['technique'][:80]}...")

        if custom:
            print(f"\n🎧 Your Custom Additions ({len(custom)} tracks):")
            for i, c in enumerate(custom, 1):
                print(f"  [{i:02d}] \"{c['title']}\" by {c['artist']} ({c.get('genre')})")
        print("\n💡 To add a new song: ./venv/bin/python scripts/train_audio_taste.py --add \"Song Title\" --artist \"Artist Name\"")

    if args.blueprint:
        print("\n🎼 Synthesizing Original Acoustic Blueprint from Your Taste DNA...")
        bp = engine.craft_original_audio_blueprint()
        print(f"   Inspiration Lineage: {bp['inspiration_ref']}")
        print(f"   Subgenre: {bp['subgenre']}")
        print(f"   Engineered Prompt:\n   \"{bp['prompt']}\"")

    if args.generate:
        print("\n☁️  Calling Meta MusicGen Cloud Engine...")
        gen = CloudMusicGenerator()
        res = gen.generate_track_from_taste()
        if res:
            path, bp = res
            print(f"\n🎉 Successfully created and mastered track: {path.name}")
            print(f"   Saved to: {path}")
            print(f"   Inspiration: {bp['inspiration_ref']}")


if __name__ == "__main__":
    main()
