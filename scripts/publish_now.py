#!/usr/bin/env python3
"""
CLI Tool: Instant Publish Engine.
Pulls next quote from Google Sheet, pairs with an audio track from Google Drive Audio Vault,
renders video with Livvic typography & subtle branding, uploads to Google Drive,
and publishes simultaneously to Instagram and Facebook Page.
"""

import sys
import uuid
from pathlib import Path
from datetime import datetime

# Add project root to path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.master_library import MasterQuoteLibrary
from core.audio_engine import sync_audio_vault_from_drive, pick_random_vault_track
from core.video_renderer import render_reel_video
from core.google_drive_storage import GoogleDriveStorage
from core.instagram_publisher import InstagramPublisher
from core.facebook_publisher import FacebookPublisher
from database.db import create_post, update_post, log_event, is_quote_text_already_published


def print_banner():
    print("""
========================================================================
         WORDS & THOUGHTFUL TONE: INSTANT PUBLISH ENGINE
    Instagram (@wordsofficialapp) & Facebook Page (WordsApp)
========================================================================
""")


def main():
    print_banner()

    # 1. Sync Audio from Google Drive Vault
    print("🎵 Syncing audio tracks from Google Drive Audio Vault...")
    tracks = sync_audio_vault_from_drive()
    chosen_audio = pick_random_vault_track()
    if chosen_audio:
        print(f"   Selected audio track: {chosen_audio.name}")
    else:
        print("   Using default system ambient audio.")

    # 2. Pull next approved quote from Google Sheet
    print("\n📜 Fetching next approved quote from Google Drive Master Sheet...")
    master_lib = MasterQuoteLibrary()
    quote_data = master_lib.get_next_quote_for_reel()

    if not quote_data:
        print("❌ No approved, unused quotes found in the Master Google Sheet.")
        print("   Run './venv/bin/python scripts/craft_quotes_foundry.py --count 10 --sync' to add more!")
        return

    quote_id = quote_data["id"]
    quote_text = quote_data["quote"]
    hook = quote_data.get("hook", "A quiet reminder for today.")
    category = quote_data.get("category", "Mindset")

    print(f"   Quote [{quote_id}]: \"{quote_text}\"")
    print(f"   Category: {category} | Hook: \"{hook}\"")

    post_id = f"post_{uuid.uuid4().hex[:12]}"
    hashtags = "#wordsofficialapp #wordsapp #mindset #stoicism #discipline #dailyquotes #focus"
    cta = "Words — Daily Quotes & Lockscreen Widget. Link in bio to download."

    # Duplicate guard before rendering/publishing
    ig_pub = InstagramPublisher()
    if is_quote_text_already_published(quote_text):
        print("\n🛑 Duplicate guard: quote already exists in published history. Aborting publish_now.")
        log_event("WARNING", "publish_now", f"Blocked duplicate quote from DB history: {quote_id}")
        return
    try:
        if ig_pub.has_recent_quote(quote_text, limit=40):
            print("\n🛑 Duplicate guard: quote already found in recent Instagram posts. Aborting publish_now.")
            log_event("WARNING", "publish_now", f"Blocked duplicate quote from Instagram history: {quote_id}")
            return
    except Exception as e:
        print(f"\n⚠️  Duplicate guard notice: {e}. Continuing publish.")
        log_event("WARNING", "publish_now", f"Duplicate guard check failed: {e}")

    # 3. Render 9:16 vertical Reel
    print("\n🎬 Rendering 1080x1920 Reel video with Livvic typography & brand footer...")
    video_path, cover_path = render_reel_video(
        post_id=post_id,
        quote=quote_text,
        hook=hook,
        category=category,
        audio_track=chosen_audio,
        audio_style="normal"
    )
    print(f"   Rendered: {video_path.name} ({video_path.stat().st_size} bytes)")

    # 4. Upload to Google Drive for public streaming
    print("\n☁️  Uploading video to Google Drive (Words_Marketing_Reels)...")
    storage = GoogleDriveStorage()
    storage_url = storage.upload_video(video_path)
    print(f"   Public Streaming URL: {storage_url}")

    # Build caption
    full_caption = (
        f"{hook}\n\n"
        f"\"{quote_text}\"\n\n"
        f"Perspective is everything. Keep daily high-impact wisdom right on your home screen with Words.\n\n"
        f"{cta}\n\n"
        f"{hashtags}"
    )

    create_post(
        post_id=post_id,
        quote_id=quote_id,
        hook=hook,
        quote_text=quote_text,
        caption=full_caption,
        hashtags=hashtags,
        cta=cta,
        video_filename=video_path.name,
        video_local_path=str(video_path),
        status="publishing",
        scheduled_for=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    )
    update_post(post_id, storage_url=storage_url)

    # 5. Triple Publish to Instagram Reels, Facebook Page, and Stories
    print("\n🚀 Publishing to Instagram Reels, Facebook Page, and Stories...")
    fb_pub = FacebookPublisher()

    ig_media_id = None
    fb_video_id = None
    story_id = None

    # Instagram Reel
    try:
        ig_media_id = ig_pub.publish_reel(video_url=storage_url, caption=full_caption)
        print(f"   ✅ Instagram Reel published successfully! Media ID: {ig_media_id}")
    except Exception as e:
        print(f"   ⚠️  Instagram Reel publishing failed: {e}")

    # Facebook Page Reel
    try:
        fb_video_id = fb_pub.publish_video(video_url=storage_url, title=hook, description=full_caption)
        print(f"   ✅ Facebook Page Reel published successfully! Video ID: {fb_video_id}")
    except Exception as e:
        print(f"   ⚠️  Facebook publishing failed: {e}")

    # Instagram Story (also cross-posts to Facebook Story)
    try:
        story_id = ig_pub.publish_story(video_url=storage_url)
        print(f"   ✅ Instagram Story published successfully! Story ID: {story_id}")
    except Exception as e:
        print(f"   ⚠️  Story publishing notice: {e}")

    # 6. Mark quote as used in Google Sheet
    if ig_media_id or fb_video_id:
        update_post(
            post_id,
            status="published",
            published_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            ig_media_id=ig_media_id,
            fb_post_id=fb_video_id,
            fb_status="published" if fb_video_id else "failed"
        )
        master_lib.mark_quote_used(quote_id, ig_media_id or fb_video_id)
        print(f"\n✅ Marked quote {quote_id} as USED in Google Drive Master Sheet.")
    else:
        update_post(
            post_id,
            status="failed",
            retry_count=1,
            last_error="Instant publish failed on both Instagram and Facebook."
        )

    print("\n🎉 Live dual-publishing complete!")


if __name__ == "__main__":
    main()
