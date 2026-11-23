#!/usr/bin/env python3
"""
Syncs the Master Quote Library from Google Drive directly into the Words Mobile Application.
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.master_library import MasterQuoteLibrary
from config.settings import BASE_DIR


def sync():
    master_lib = MasterQuoteLibrary()

    # Target path inside Words app
    words_app_quotes = BASE_DIR.parent / "words app/quotes_original_1000.json"
    local_fallback = BASE_DIR / "fallback_content/curated_quotes.json"

    print("Fetching Master Library from Google Drive Sheet...")
    count = master_lib.sync_to_words_app(local_fallback)

    if words_app_quotes.parent.exists():
        master_lib.sync_to_words_app(words_app_quotes)
        print(f"✓ Synced {count} quotes to Words Mobile App: {words_app_quotes}")

    print(f"✓ Synced {count} quotes to Marketing Engine Fallback: {local_fallback}")
    print("\n🎉 Complete synchronization finished! The mobile app and Instagram now run on the exact same database.")


if __name__ == "__main__":
    sync()
