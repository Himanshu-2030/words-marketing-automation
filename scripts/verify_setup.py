#!/usr/bin/env python3
"""
Environment & Credentials Verification Utility
Runs diagnostics on all configured API keys, tokens, and storage buckets.
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    LLM_PROVIDER,
    INSTAGRAM_ACCOUNT_ID,
    INSTAGRAM_ACCESS_TOKEN,
    STORAGE_PROVIDER,
    CLOUDFLARE_R2_ACCOUNT_ID,
    CLOUDFLARE_R2_ACCESS_KEY_ID,
    CLOUDFLARE_R2_PUBLIC_URL,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    FONT_PATH,
    APP_ICON_PATH
)
from core.video_renderer import get_ffmpeg_binary
from core.instagram_publisher import InstagramPublisher


def run_checks():
    print("=" * 60)
    print("WORDS MARKETING ENGINE - SYSTEM DIAGNOSTICS")
    print("=" * 60)

    # 1. Assets Check
    print("\n1. ASSETS & DEPENDENCIES:")
    ffmpeg_bin = get_ffmpeg_binary()
    print(f"  [✓] FFmpeg: {ffmpeg_bin}")
    print(f"  [{'✓' if FONT_PATH.exists() else '✗'}] Primary Font: {FONT_PATH}")
    print(f"  [{'✓' if APP_ICON_PATH.exists() else '✗'}] App Icon: {APP_ICON_PATH}")

    # 2. LLM Content Generation Check
    print("\n2. LLM CONTENT GENERATION:")
    if GEMINI_API_KEY:
        masked_key = GEMINI_API_KEY[:6] + "..." + GEMINI_API_KEY[-4:]
        print(f"  [✓] Gemini API Key configured ({masked_key})")
    elif GROQ_API_KEY:
        masked_key = GROQ_API_KEY[:6] + "..." + GROQ_API_KEY[-4:]
        print(f"  [✓] Groq API Key configured ({masked_key})")
    else:
        print("  [!] No LLM API key detected.")
        print("      -> Safe Mode Active: The engine will seamlessly use the curated 1,000-quote fallback library.")

    # 3. Instagram & Facebook Graph API Check
    print("\n3. META GRAPH API (INSTAGRAM & FACEBOOK):")
    from core.facebook_publisher import FacebookPublisher
    publisher = InstagramPublisher()
    fb_publisher = FacebookPublisher()

    if publisher.is_configured():
        masked_token = INSTAGRAM_ACCESS_TOKEN[:8] + "..." + INSTAGRAM_ACCESS_TOKEN[-4:]
        print(f"  [✓] IG Account ID: {INSTAGRAM_ACCOUNT_ID}")
        print(f"  [✓] Meta Access Token: {masked_token}")
        ok, msg = publisher.verify_credentials()
        if ok:
            print(f"  [✓] Instagram Connection: {msg}")
        else:
            print(f"  [✗] Instagram Connection Warning: {msg}")
    else:
        print("  [!] Instagram credentials not yet configured in .env.")
        print("      -> The engine is running in Dry-Run / Simulation Mode.")

    if fb_publisher.is_configured():
        ok, msg = fb_publisher.verify_credentials()
        if ok:
            print(f"  [✓] Facebook Connection: {msg}")
        else:
            print(f"  [✗] Facebook Connection Warning: {msg}")
    else:
        print("  [!] Facebook Page ID not set in .env (Simulated mode active).")

    # 4. Storage Check
    print("\n4. MEDIA STORAGE:")
    print(f"  [i] Primary Provider: {STORAGE_PROVIDER.upper()}")
    if STORAGE_PROVIDER == "google_drive":
        from core.google_drive_storage import GoogleDriveStorage
        gdrive = GoogleDriveStorage()
        if gdrive.is_configured():
            print("  [✓] Google Drive API Service Account Authenticated.")
            print(f"  [✓] Folder ID: {gdrive.folder_id or 'Root Drive'}")
        else:
            print("  [!] Google Drive Service Account not yet configured in .env.")
            print("      -> Simulation mode active for media storage.")
    elif STORAGE_PROVIDER == "cloudflare_r2":
        if CLOUDFLARE_R2_ACCOUNT_ID and CLOUDFLARE_R2_ACCESS_KEY_ID:
            print(f"  [✓] Cloudflare R2 configured (Account: {CLOUDFLARE_R2_ACCOUNT_ID[:8]}...)")
            print(f"  [✓] Public Base URL: {CLOUDFLARE_R2_PUBLIC_URL or 'Default r2.dev'}")
        else:
            print("  [!] Cloudflare R2 credentials not set.")
            print("      -> Local / Simulated URL mode active.")

    # 5. Telegram Notifications
    print("\n5. TELEGRAM NOTIFICATIONS (OPTIONAL):")
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        print("  [✓] Telegram Bot configured for live phone alerts.")
    else:
        print("  [-] Telegram notifications disabled (optional).")

    print("\n" + "=" * 60)
    print("DIAGNOSTICS COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    run_checks()
