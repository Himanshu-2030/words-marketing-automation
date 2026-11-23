#!/usr/bin/env python3
"""
CLI Command: Generate Bulk Reels & Advance Schedule
Generates N motivational reels, renders videos, uploads them, and sets up the publishing calendar.
Usage:
  python scripts/generate_batch.py --count 14 --interval 12
"""

import sys
import argparse
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import init_db, get_scheduled_queue_count
from core.scheduler import MarketingScheduler


def main():
    parser = argparse.ArgumentParser(description="Generate and advance-schedule bulk Reels.")
    parser.add_argument("--count", type=int, default=14, help="Number of reels to generate (default: 14)")
    parser.add_argument("--interval", type=int, default=12, help="Hours between consecutive posts (default: 12)")
    args = parser.parse_args()

    init_db()
    scheduler = MarketingScheduler()

    print(f"Generating batch of {args.count} Reels (interval: {args.interval}h)...")
    post_ids = scheduler.schedule_batch(count=args.count, interval_hours=args.interval)

    total_scheduled = get_scheduled_queue_count()
    print(f"\n[DONE] Successfully generated and scheduled {len(post_ids)} Reels!")
    print(f"Active Queue Depth: {total_scheduled} scheduled Reels waiting in calendar.")


if __name__ == "__main__":
    main()
