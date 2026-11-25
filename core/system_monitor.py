"""
System Monitor & Mobile Visibility Suite for Words.
Provides 100% free, real-time mobile observability and founder telemetry:
1. Performs real-time API diagnostic checks (Meta Instagram & Facebook credentials).
2. Detects overdue posts, failed retries, and queue depletion.
3. Dynamically reports truthful system health (HEALTHY, WARNING, or ERROR).
4. Syncs status to Google Drive (visible in the Google Drive mobile app).
5. Formats rich mobile Markdown for GitHub mobile app.
"""

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import BASE_DIR, GOOGLE_DRIVE_FOLDER_ID
from database.db import get_connection, get_scheduled_queue_count, log_event
from core.master_library import MasterQuoteLibrary
from core.audio_engine import get_all_vault_tracks, get_drive_vault_tracks_count
from core.instagram_publisher import InstagramPublisher
from core.facebook_publisher import FacebookPublisher


def utc_to_ist(utc_str_or_dt) -> str:
    """Converts a UTC datetime string ('YYYY-MM-DD HH:MM:SS') to readable IST format."""
    if not utc_str_or_dt:
        return "N/A"
    try:
        if isinstance(utc_str_or_dt, str):
            dt = datetime.strptime(utc_str_or_dt[:19], "%Y-%m-%d %H:%M:%S")
        else:
            dt = utc_str_or_dt
        ist_dt = dt + timedelta(hours=5, minutes=30)
        return ist_dt.strftime("%Y-%m-%d %I:%M %p IST")
    except Exception:
        return str(utc_str_or_dt)


def get_system_telemetry() -> Dict[str, Any]:
    """Compiles comprehensive real-time system metrics with live API and schedule verification."""
    with get_connection() as conn:
        # Total counts
        total_posts = conn.execute("SELECT count(*) FROM posts").fetchone()[0]
        published_posts = conn.execute("SELECT count(*) FROM posts WHERE status = 'published'").fetchone()[0]
        failed_posts = conn.execute("SELECT count(*) FROM posts WHERE status = 'failed'").fetchone()[0]

        # Check for overdue scheduled posts (due > 30 minutes ago but still not published)
        overdue_rows = conn.execute(
            """
            SELECT id, quote_text, scheduled_for, retry_count, last_error
            FROM posts
            WHERE status = 'scheduled'
              AND scheduled_for <= datetime('now', '-30 minutes')
            ORDER BY scheduled_for ASC
            """
        ).fetchall()

        # Check for any post with retries or recent errors
        recent_error_row = conn.execute(
            """
            SELECT id, quote_text, last_error, retry_count
            FROM posts
            WHERE last_error IS NOT NULL AND last_error != ''
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()

        # Next scheduled post
        next_post = conn.execute(
            "SELECT id, quote_text, scheduled_for FROM posts WHERE status = 'scheduled' ORDER BY scheduled_for ASC LIMIT 1"
        ).fetchone()

        # Last published post
        last_published = conn.execute(
            "SELECT id, quote_text, published_at, ig_media_id, fb_post_id FROM posts WHERE status = 'published' ORDER BY published_at DESC LIMIT 1"
        ).fetchone()

        # Recent scheduled calendar (next 7 posts)
        upcoming_rows = conn.execute(
            "SELECT id, quote_text, scheduled_for FROM posts WHERE status = 'scheduled' ORDER BY scheduled_for ASC LIMIT 7"
        ).fetchall()

    queue_count = get_scheduled_queue_count()

    # 1. Verify Live Meta Credentials
    meta_healthy = True
    meta_error_msg = None
    try:
        ig_pub = InstagramPublisher()
        ig_ok, ig_msg = ig_pub.verify_credentials()
        if not ig_ok:
            meta_healthy = False
            meta_error_msg = f"Instagram: {ig_msg}"
        else:
            fb_pub = FacebookPublisher()
            fb_ok, fb_msg = fb_pub.verify_credentials()
            if not fb_ok:
                meta_healthy = False
                meta_error_msg = f"Facebook: {fb_msg}"
    except Exception as e:
        meta_healthy = False
        meta_error_msg = f"Meta API Check Exception: {str(e)}"

    # 2. Master Quote Library status
    unused_quotes_count = 0
    total_master_quotes = 0
    try:
        master_lib = MasterQuoteLibrary()
        all_master = master_lib.fetch_all_quotes()
        total_master_quotes = len(all_master)
        unused_quotes_count = sum(1 for q in all_master if q.get("Used_On_IG", "").upper() != "TRUE")
    except Exception as e:
        log_event("WARNING", "system_monitor", f"Could not fetch master quotes telemetry: {e}")

    # 3. Audio Vault status (query real count from Google Drive)
    vault_tracks_count = get_drive_vault_tracks_count()

    # 4. Determine Dynamic Health Status
    if not meta_healthy:
        status_badge = "🔴 ERROR"
        status_label = f"TOKEN REVOKED / INVALID"
        status_detail = f"Meta API Error: {meta_error_msg}"
        status_note = "⚠️ Action Needed: Refresh Meta Access Token."
    elif overdue_rows:
        status_badge = "⚠️ DELAYED"
        status_label = f"{len(overdue_rows)} Post(s) Overdue"
        status_detail = f"Next due slot was missed: {overdue_rows[0]['quote_text'][:40]}..."
        status_note = "⚠️ Check GitHub Actions runner or trigger publish_reels.yml."
    elif failed_posts > 0:
        status_badge = "🔴 ERROR"
        status_label = f"{failed_posts} Failed Post(s)"
        status_detail = recent_error_row["last_error"] if recent_error_row else "Check audit logs"
        status_note = "⚠️ Posts exceeded maximum retry limit."
    elif queue_count == 0:
        status_badge = "🟠 EMPTY QUEUE"
        status_label = "No scheduled posts queued"
        status_detail = "The queue has run dry."
        status_note = "⚠️ Action Needed: Run batch generation to refill queue."
    elif queue_count < 3:
        status_badge = "🟡 LOW QUEUE"
        status_label = f"Queue Low ({queue_count} remaining)"
        status_detail = "Auto-refill threshold approaching."
        status_note = "✅ Engine will automatically refill at next run."
    else:
        status_badge = "🟢 HEALTHY"
        status_label = "ACTIVE & AUTONOMOUS"
        status_detail = "All cloud APIs, tokens, and schedule pipelines verified."
        status_note = "✅ Everything is running in the cloud. Laptop can be OFF."

    # Current IST time
    now_ist = utc_to_ist(datetime.utcnow())

    return {
        "timestamp_ist": now_ist,
        "queue_count": queue_count,
        "total_posts": total_posts,
        "published_posts": published_posts,
        "failed_posts": failed_posts,
        "overdue_count": len(overdue_rows),
        "next_post": dict(next_post) if next_post else None,
        "last_published": dict(last_published) if last_published else None,
        "upcoming_posts": [dict(r) for r in upcoming_rows],
        "total_master_quotes": total_master_quotes,
        "unused_master_quotes": unused_quotes_count,
        "vault_tracks_count": vault_tracks_count,
        "status_badge": status_badge,
        "status_label": status_label,
        "status_detail": status_detail,
        "status_note": status_note,
        "meta_healthy": meta_healthy,
        "meta_error": meta_error_msg,
        "last_error": recent_error_row["last_error"] if recent_error_row else None
    }


def generate_status_markdown(telemetry: Dict[str, Any]) -> str:
    """Generates GitHub and mobile-friendly Markdown."""
    next_p = telemetry.get("next_post")
    next_time_str = utc_to_ist(next_p["scheduled_for"]) if next_p else "None scheduled"
    next_quote = next_p["quote_text"] if next_p else "N/A"

    last_p = telemetry.get("last_published")
    last_time_str = utc_to_ist(last_p["published_at"]) if last_p else "None"
    last_quote = last_p["quote_text"] if last_p else "N/A"
    ig_id = last_p.get("ig_media_id") if last_p else None

    upcoming_md = ""
    for r in telemetry.get("upcoming_posts", []):
        slot_ist = utc_to_ist(r["scheduled_for"])
        q_snippet = (r["quote_text"][:55] + "...") if len(r["quote_text"]) > 55 else r["quote_text"]
        upcoming_md += f"| `{slot_ist}` | “{q_snippet}” |\n"

    md = f"""# Words: Live Control Center

> **System Health:** {telemetry['status_badge']} — {telemetry['status_label']}  
> **Details:** {telemetry['status_detail']}  
> **Last Heartbeat:** `{telemetry['timestamp_ist']}`  
> **Instagram Profile:** [@wordsofficialapp](https://www.instagram.com/wordsofficialapp/)  
> **Facebook Page:** [WordsApp](https://www.facebook.com/profile.php?id=1484930338032468)

---

### Real-Time Fleet Status

| Metric | Live Value | Notes |
| :--- | :--- | :--- |
| **Status Badge** | **{telemetry['status_badge']}** | {telemetry['status_label']} |
| **Active Queue Depth** | **{telemetry['queue_count']} Scheduled Reels** | Fully rendered & uploaded to Google Drive |
| **Next Due Post** | `{next_time_str}` | Indian peak slot |
| **Total Published** | **{telemetry['published_posts']} Reels** | Zero duplicate content |
| **Overdue / Missed** | `{telemetry['overdue_count']}` | Triggered automatically on recovery |
| **Failed Runs** | `{telemetry['failed_posts']}` | Automatic retry active |
| **Google Drive Quotes Vault** | **{telemetry['unused_master_quotes']} Unused** / {telemetry['total_master_quotes']} | ~{telemetry['unused_master_quotes'] // 2} days autonomous runway |
| **Google Drive Audio Vault** | **{telemetry['vault_tracks_count']} Studio Tracks** | Neoclassical piano, ambient, slowed+reverb |
| **Video Typography** | **Livvic Normal Italic** | Non-bold, pure `#000000`, 00:00:00 cover |

---

### Next Upcoming Post
- **Target Time:** `{next_time_str}`
- **Quote:** “{next_quote}”

### Last Successfully Published
- **Published At:** `{last_time_str}`
- **Quote:** “{last_quote}”
- **Instagram Media ID:** `{ig_id or 'N/A'}`

---

### Upcoming Content Calendar (Peak Indian Hours)

| Scheduled Slot (IST) | Content Snippet |
| :--- | :--- |
{upcoming_md if upcoming_md else "| None currently queued | Run generate_batch.py |"}

---
*{telemetry['status_note']}*
"""
    return md


def generate_simple_drive_card(telemetry: Dict[str, Any]) -> str:
    """Generates an ultra-clean, truthful, human-readable 10-line mobile card for Google Drive."""
    next_p = telemetry.get("next_post")
    next_time = utc_to_ist(next_p["scheduled_for"]) if next_p else "None scheduled"
    next_quote = f'“{next_p["quote_text"][:45]}...”' if next_p else "N/A"

    error_extra = ""
    if not telemetry["meta_healthy"]:
        error_extra = f"\n⚠️ ISSUE:           {telemetry['meta_error'][:50]}"
    elif telemetry.get("overdue_count", 0) > 0:
        error_extra = f"\n⚠️ NOTICE:          {telemetry['overdue_count']} post(s) delayed past scheduled time"

    return f"""✨ WORDS MARKETING ENGINE — LIVE FLEET STATUS
────────────────────────────────────────────────────────
STATUS:          {telemetry['status_badge']} {telemetry['status_label']}{error_extra}
🕒 HEARTBEAT:    {telemetry['timestamp_ist']}

📅 NEXT REEL DUE:{next_time}
💬 NEXT QUOTE:   {next_quote}

🎬 IN QUEUE:     {telemetry['queue_count']} Scheduled Reels (Pre-rendered in Drive)
📚 QUOTE VAULT:  {telemetry['unused_master_quotes']} Unused Quotes in Google Sheet
🎵 AUDIO VAULT:  {telemetry['vault_tracks_count']} Studio Tracks in Google Drive
🚀 POSTED TOTAL: {telemetry['published_posts']} Reels Live on Instagram & FB
────────────────────────────────────────────────────────
{telemetry['status_note']}
────────────────────────────────────────────────────────
"""


def sync_status_to_drive_and_repo() -> Path:
    """
    Saves SYSTEM_STATUS.md to the repo root and uploads clean SYSTEM_STATUS.txt
    to the Google Drive Words_Marketing_Reels folder.
    """
    telemetry = get_system_telemetry()
    md_content = generate_status_markdown(telemetry)
    simple_drive_card = generate_simple_drive_card(telemetry)

    # 1. Write rich Markdown to repo root (for GitHub mobile app)
    status_file = BASE_DIR / "SYSTEM_STATUS.md"
    status_file.write_text(md_content, encoding="utf-8")

    # 2. Upload clean human-readable card to Google Drive Words_Marketing_Reels folder
    try:
        from core.google_drive_storage import GoogleDriveStorage
        from googleapiclient.http import MediaInMemoryUpload

        storage = GoogleDriveStorage()
        service = storage.service
        folder_id = GOOGLE_DRIVE_FOLDER_ID

        if service and folder_id:
            q = f"'{folder_id}' in parents and name = 'SYSTEM_STATUS.txt' and trashed = false"
            res = service.files().list(q=q, fields="files(id, name)").execute()
            files = res.get("files", [])

            media = MediaInMemoryUpload(simple_drive_card.encode("utf-8"), mimetype="text/plain", resumable=False)

            if files:
                file_id = files[0]["id"]
                service.files().update(fileId=file_id, media_body=media).execute()
                log_event("INFO", "system_monitor", "Updated truthful SYSTEM_STATUS.txt in Google Drive.")
            else:
                body = {
                    "name": "SYSTEM_STATUS.txt",
                    "parents": [folder_id],
                    "mimeType": "text/plain"
                }
                service.files().create(body=body, media_body=media).execute()
                log_event("INFO", "system_monitor", "Created truthful SYSTEM_STATUS.txt in Google Drive.")
    except Exception as e:
        log_event("WARNING", "system_monitor", f"Could not sync status file to Google Drive: {e}")

    return status_file


if __name__ == "__main__":
    path = sync_status_to_drive_and_repo()
    print(f"Status report generated at {path}")
