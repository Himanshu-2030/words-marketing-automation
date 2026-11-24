#!/usr/bin/env python3
"""
CLI Worker: Publish Due Reels & Maintain Queue
1. Checks for posts scheduled for publication (scheduled_for <= now)
2. Publishes them to Instagram
3. Checks if the queue is low (below 5 posts) and automatically generates a fresh batch
Usage:
  python scripts/publish_due.py
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import init_db, get_scheduled_queue_count
from core.scheduler import MarketingScheduler


def main():
    init_db()
    scheduler = MarketingScheduler()

    print("Checking for due Instagram Reels...")
    published_ids = scheduler.publish_due_reels()

    if published_ids:
        print(f"Published {len(published_ids)} Reel(s): {', '.join(published_ids)}")
    else:
        print("No Reels currently due for publication.")

    # Auto-refill check
    remaining = get_scheduled_queue_count()
    print(f"Remaining queue depth: {remaining} Reel(s)")

    if remaining < 5:
        print("Queue is below threshold (5). Automatically generating refill batch...")
        new_ids = scheduler.auto_refill_if_low(min_threshold=5, refill_count=10)
        if new_ids:
            print(f"Refilled queue with {len(new_ids)} new scheduled Reels.")

    # 4. Update status telemetry in Google Drive and repo
    try:
        from core.system_monitor import sync_status_to_drive_and_repo
        sync_status_to_drive_and_repo()
        print("Updated live SYSTEM_STATUS in Google Drive and repo.")
    except Exception as e:
        print(f"Note: Status sync notice: {e}")


if __name__ == "__main__":
    main()
