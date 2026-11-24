#!/usr/bin/env python3
"""
CLI Tool: System Status & Mobile Observability Check.
Generates real-time health telemetry and syncs status to Google Drive.
Usage:
  python scripts/check_status.py
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.system_monitor import sync_status_to_drive_and_repo, get_system_telemetry, utc_to_ist


def main():
    print("Fetching real-time marketing fleet telemetry...")
    status_file = sync_status_to_drive_and_repo()
    telemetry = get_system_telemetry()

    print("\n" + "=" * 65)
    print("             WORDS & THOUGHTFUL TONE: SYSTEM FLEET")
    print("=" * 65)
    print(f"Status:                 {telemetry['status']}")
    print(f"Current Time:           {telemetry['timestamp_ist']}")
    print(f"Scheduled Queue Depth:  {telemetry['queue_count']} Reels waiting in calendar")
    
    if telemetry.get('next_post'):
        np = telemetry['next_post']
        print(f"Next Due Reel:          {utc_to_ist(np['scheduled_for'])}")
        print(f"Next Quote:             “{np['quote_text']}”")
    else:
        print("Next Due Reel:          None scheduled")

    print(f"Total Published:        {telemetry['published_posts']} Reels")
    print(f"Failed Runs:            {telemetry['failed_posts']}")
    print(f"Master Quotes in Drive: {telemetry['unused_master_quotes']} Unused / {telemetry['total_master_quotes']} Total")
    print(f"Audio Vault Tracks:     {telemetry['vault_tracks_count']} Studio Tracks")
    print("=" * 65)
    print(f"📄 Local Status Doc:     {status_file}")
    print(f"☁️ Google Drive Doc:    SYSTEM_STATUS.txt (in Words_Marketing_Reels)")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
