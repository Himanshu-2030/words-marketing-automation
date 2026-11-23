#!/usr/bin/env python3
"""
CLI Worker: Sync Instagram Insights
Fetches engagement, views, reach, and likes for published Reels.
Usage:
  python scripts/sync_metrics.py
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import init_db
from core.analytics import AnalyticsTracker


def main():
    init_db()
    tracker = AnalyticsTracker()

    print("Syncing Instagram Insights for published Reels...")
    count = tracker.sync_all_published(limit=30)
    print(f"Synced performance metrics for {count} Reel(s).")


if __name__ == "__main__":
    main()
