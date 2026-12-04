#!/usr/bin/env python3
"""One-off: give the whole scheduled queue fresh, varied audio.

For every post currently in the 'scheduled' state, this re-renders the reel
from its DB-stored quote_text (the poster is deterministic, so the visuals are
identical) but with a freshly-picked vault track + mastering style. The new MP4
is uploaded to Google Drive, which creates a brand-new Drive file, so URLs that
have already been published are never touched. Finally the post's storage_url
is swapped in place, but ONLY while the post is still 'scheduled' — so if the
local publisher claims a post mid-batch, that post keeps its old working video
instead of pointing at something half-written.

Safe to run repeatedly. Uses the project venv + system ffmpeg + Drive OAuth.

Usage:
    source venv/bin/activate
    python scripts/rerender_queue_audio.py --dry-run --limit 1   # render only, verify
    python scripts/rerender_queue_audio.py --limit 1             # test one upload end-to-end
    python scripts/rerender_queue_audio.py                       # process the whole queue
"""
import argparse
import sys
from pathlib import Path

# Ensure project root is importable when run from anywhere
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import get_connection, log_event
from core.video_renderer import render_reel_video
from core.google_drive_storage import GoogleDriveStorage
from core.system_monitor import sync_status_to_drive_and_repo


def atomic_swap_url(post_id: str, new_url: str) -> bool:
    """
    Swap a post's storage_url only if it is still in the 'scheduled' state.
    Returns True if the row was actually changed, False if the post was
    claimed/published/failed in the meantime (leaving its old URL intact).
    """
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE posts SET storage_url=? WHERE id=? AND status='scheduled'",
            (new_url, post_id),
        )
        return cur.rowcount > 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Re-render the scheduled queue with fresh audio.")
    ap.add_argument("--limit", type=int, default=0, help="Process at most N posts (0 = all).")
    ap.add_argument("--dry-run", action="store_true",
                    help="Render locally only; do NOT upload to Drive or touch the DB.")
    ap.add_argument("--verify", action="store_true",
                    help="After upload, run the Meta crawler-style byte check on the new URL.")
    args = ap.parse_args()

    storage = GoogleDriveStorage()
    if not storage.is_configured() and not args.dry_run:
        print("Google Drive is not configured in this environment; aborting (no safe upload target).")
        log_event("ERROR", "rerender_audio", "Aborted: Google Drive not configured.")
        return 1

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, quote_text, hook FROM posts WHERE status='scheduled' "
            "ORDER BY scheduled_for ASC"
        ).fetchall()
    posts = [dict(r) for r in rows]
    if args.limit:
        posts = posts[:args.limit]

    if not posts:
        print("No scheduled posts found; nothing to do.")
        return 0

    print(f"Re-rendering {len(posts)} scheduled post(s) with fresh audio...")
    print(f"Mode: {'DRY RUN (local render only)' if args.dry_run else 'LIVE (upload + DB swap)'}\n")

    ok = skipped = failed = 0
    for i, p in enumerate(posts, 1):
        pid = p["id"]
        quote = p["quote_text"]
        hook = p["hook"] or ""
        try:
            # Deterministic poster from the quote; fresh track + style chosen inside.
            video_path, _cover = render_reel_video(post_id=pid, quote=quote, hook=hook)
            if not video_path.exists():
                raise RuntimeError(f"render did not produce {video_path.name}")

            if args.dry_run:
                print(f"[{i}/{len(posts)}] {pid} DRY  -> {video_path.name} ({video_path.stat().st_size//1024} KB, not uploaded)")
                ok += 1
                continue

            # Brand-new Drive file; already-published URLs are untouched.
            new_url = storage.upload_video(video_path, filename=video_path.name)

            if args.verify:
                good, msg = storage.test_direct_url_for_meta(new_url)
                if not good:
                    # Uploaded but Meta can't reach it — do NOT swap; keep the old URL.
                    log_event("ERROR", "rerender_audio", f"{pid}: new URL failed Meta crawl check ({msg}); keeping old URL.")
                    print(f"[{i}/{len(posts)}] {pid} VERIFY FAIL -> {msg} (old URL kept)")
                    failed += 1
                    continue

            if atomic_swap_url(pid, new_url):
                ok += 1
                print(f"[{i}/{len(posts)}] {pid} OK    -> {new_url}")
            else:
                skipped += 1
                log_event("WARNING", "rerender_audio",
                          f"{pid}: left 'scheduled' state mid-batch; new URL not applied (post claimed/published).")
                print(f"[{i}/{len(posts)}] {pid} SKIP  (no longer scheduled; old URL kept)")
        except Exception as e:
            failed += 1
            log_event("ERROR", "rerender_audio", f"{pid}: re-render/upload failed: {e}")
            print(f"[{i}/{len(posts)}] {pid} FAIL  -> {e} (old URL kept)")

    print(f"\nDone: {ok} re-rendered, {skipped} skipped, {failed} failed (of {len(posts)} total).")

    if not args.dry_run:
        log_event("INFO", "rerender_audio",
                  f"Re-render batch: {ok} ok, {skipped} skipped, {failed} failed (of {len(posts)}).")
        try:
            sync_status_to_drive_and_repo()
            print("Refreshed SYSTEM_STATUS card + Drive status sync.")
        except Exception as e:
            log_event("WARNING", "rerender_audio", f"Post-batch status sync failed: {e}")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
