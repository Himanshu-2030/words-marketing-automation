#!/usr/bin/env python3
"""
CLI Command Tool: Quote Foundry Crafting & Curation Engine.
Generates, critiques, deduplicates, and syncs high-impact quotes to the Master Vault in Google Drive.
"""

import sys
import argparse
from pathlib import Path

# Add project root to path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from quote_foundry.vault_sync import VaultSync
from quote_foundry.generator import QuoteGenerator
from core.master_library import MasterQuoteLibrary


def print_banner():
    print("""
========================================================================
             WORDS & THOUGHTFUL TONE: QUOTE FOUNDRY
    Original • Monetizable • Non-Repetitive • Multi-Model AI
========================================================================
""")


def main():
    parser = argparse.ArgumentParser(description="Craft and curate original quotes for Words and Thoughtful Tone.")
    parser.add_argument("--count", type=int, default=10, help="Number of quotes to craft (default: 10)")
    parser.add_argument("--category", type=str, default="Discipline & Focus", help="Theme category")
    parser.add_argument("--min-score", type=int, default=8, help="Minimum critic score to approve (1-10, default: 8)")
    parser.add_argument("--sync", action="store_true", help="Sync approved quotes directly to Master Google Sheet")
    parser.add_argument("--replace-all", action="store_true", help="Replace the entire Master Sheet with freshly minted quotes")
    args = parser.parse_args()

    print_banner()

    gen = QuoteGenerator()
    active_keys = []
    if gen.anthropic_key:
        active_keys.append("Anthropic Claude 3.5 Sonnet")
    if gen.openai_key:
        active_keys.append("OpenAI GPT-4o")
    if gen.gemini_key:
        active_keys.append("Google Gemini 1.5 Flash")
    if gen.groq_key:
        active_keys.append("Groq Llama 3.3 70B")

    if active_keys:
        print(f"🤖 Connected AI Engines: {', '.join(active_keys)}")
    else:
        print("💡 No LLM API key detected in .env.")
        print("   -> Using the built-in 6-Architecture De-Novo Aphorism Bank.")
        print("   -> To connect Claude, ChatGPT, or Gemini online, add your API key in .env:")
        print("      GEMINI_API_KEY=your_key (Free at https://aistudio.google.com)")
        print("      OPENAI_API_KEY=your_key")
        print("      ANTHROPIC_API_KEY=your_key")

    print(f"\n⚙️  Running Foundry Pipeline: {args.count} quotes | Category: '{args.category}' | Min Score: {args.min_score}")
    print("------------------------------------------------------------------------")

    vault_sync = VaultSync()
    quotes = vault_sync.craft_and_curate(
        category=args.category,
        count=args.count,
        min_critic_score=args.min_score
    )

    if not quotes:
        print("\n❌ No quotes passed the strict editorial critic and deduplication filters.")
        return

    print(f"\n✅ Successfully curated {len(quotes)} elite aphorisms:\n")
    for i, q in enumerate(quotes, 1):
        arch = q.get("architecture", "Aphorism")
        score = q.get("critic_score", "Approved")
        hook = q.get("hook", "")
        print(f"[{i:02d}] \"{q['quote']}\"")
        print(f"     Architecture: {arch} | Critic Score: {score}/10")
        if hook:
            print(f"     Hook: \"{hook}\"")
        print()

    # Sync to vault
    if args.replace_all:
        confirm = input(f"⚠️  Are you sure you want to REPLACE ALL existing quotes in the Master Sheet with these {len(quotes)} quotes? (y/n): ")
        if confirm.lower() == 'y':
            lib = MasterQuoteLibrary()
            count = lib.replace_all_quotes(quotes)
            print(f"🚀 Replaced Master Sheet with {count} curated quotes.")
    elif args.sync:
        added = vault_sync.sync_to_vault(quotes)
        print(f"🚀 Synced {added} quotes to the Master Google Sheet in Google Drive!")
        print("   Single source of truth is updated for both IG/FB and the Words App.")
    else:
        print("💡 Note: Run with '--sync' to automatically push approved quotes to the Google Drive Master Sheet.")


if __name__ == "__main__":
    main()
