#!/usr/bin/env python3
"""
End-to-End Pipeline Dry Run Test
Tests:
1. Database initialization
2. Motivational content generation (LLM / Curated Fallback)
3. Duplicate detection
4. High-resolution 9:16 vertical Reel rendering (FFmpeg)
5. Cloud storage upload / simulated URL
6. Instagram publishing / simulated publish
7. Analytics schema & system event logging
"""

import os
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime, timedelta
from database.db import init_db, get_connection, log_event
from core.scheduler import MarketingScheduler


def main():
    print("=" * 60)
    print("RUNNING END-TO-END MARKETING ENGINE TEST PIPELINE")
    print("=" * 60)

    # 1. Initialize Database
    print("\n[Step 1/5] Initializing Database...")
    init_db()
    print("  ✓ Database initialized successfully.")

    scheduler = MarketingScheduler()

    # 2. Generate and Schedule 1 Reel (scheduled 1 minute in the past so it is immediately due!)
    print("\n[Step 2/5] Generating Content & Rendering Reel Video...")
    due_time = datetime.utcnow() - timedelta(minutes=1)
    post_id = scheduler.generate_and_schedule_reel(due_time)
    print(f"  ✓ Reel generated, rendered & scheduled: {post_id}")

    # Inspect the created post
    with get_connection() as conn:
        post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        print(f"  Quote: “{post['quote_text']}”")
        print(f"  Video: {post['video_filename']} ({os.path.getsize(post['video_local_path'])} bytes)")
        print(f"  Storage URL: {post['storage_url']}")

    # 3. Test Publishing
    print("\n[Step 3/5] Testing Publishing Worker...")
    published = scheduler.publish_due_reels()
    print(f"  ✓ Published {len(published)} due reels. Post ID: {published}")

    # 4. Verify Database State
    print("\n[Step 4/5] Verifying State & Logs...")
    with get_connection() as conn:
        post_after = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        print(f"  Final Post Status: {post_after['status']}")
        print(f"  Meta Media ID: {post_after['ig_media_id']}")
        print(f"  Published At: {post_after['published_at']}")

        log_count = conn.execute("SELECT COUNT(*) as count FROM system_logs").fetchone()["count"]
        print(f"  Total System Logs: {log_count}")

    # 5. Summary
    print("\n[Step 5/5] Success Check:")
    if post_after["status"] == "published":
        print("  🎉 PIPELINE TEST PASSED FLIP-FREE AND END-TO-END!")
    else:
        print(f"  ⚠️ Pipeline finished with status: {post_after['status']}")

    print("=" * 60)


if __name__ == "__main__":
    main()
