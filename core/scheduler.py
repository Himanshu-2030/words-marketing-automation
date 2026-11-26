import uuid
import random
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from database.db import (
    get_connection,
    create_post,
    update_post,
    claim_due_posts,
    get_scheduled_queue_count,
    is_quote_text_already_published,
    mark_quote_used,
    log_event
)
from core.content_generator import generate_post_content
from core.video_renderer import render_reel_video
from core.storage_manager import StorageManager
from core.instagram_publisher import InstagramPublisher
from core.facebook_publisher import FacebookPublisher
from core.notifier import Notifier
from core.master_library import MasterQuoteLibrary


def get_next_ist_slots(count: int = 14, start_after: Optional[datetime] = None) -> List[datetime]:
    """
    Computes consecutive organic human publishing slots matching founder preferences:
    - Avoids early mornings (strictly no 8:00 AM or 9:00 AM).
    - Varied day/evening windows (11:00 AM, 12:00 PM, 02:00 PM, 06:00 PM, 07:00 PM).
    - Mostly night slots around 10:00 PM and 11:00 PM (peak reflection & scrolling).
    - Natural minute jitter (e.g. 10:14 PM, 11:28 PM, 02:18 PM) for organic algorithm performance.
    """
    now_utc = start_after or datetime.utcnow()
    ist_offset = timedelta(hours=5, minutes=30)
    current_ist = now_utc + ist_offset

    daytime_hours = [11, 12, 14, 18, 19]
    night_hours = [22, 22, 22, 23, 23]  # Weighted heavily to 10pm & 11pm

    slots_ist = []
    check_day = current_ist.date()

    while len(slots_ist) < count:
        # Day / Evening slot with natural jitter
        h_day = random.choice(daytime_hours)
        m_day = random.randint(8, 45)
        slot1 = datetime(check_day.year, check_day.month, check_day.day, h_day, m_day, 0)

        # Night slot (mostly 10pm / 11pm) with natural jitter
        h_night = random.choice(night_hours)
        m_night = random.randint(5, 45)
        slot2 = datetime(check_day.year, check_day.month, check_day.day, h_night, m_night, 0)

        if slot1 > current_ist and len(slots_ist) < count:
            slots_ist.append(slot1)
        if slot2 > current_ist and len(slots_ist) < count:
            slots_ist.append(slot2)

        check_day += timedelta(days=1)

    slots_ist.sort()
    return [s - ist_offset for s in slots_ist]


class MarketingScheduler:
    """
    Orchestrates automated batch generation, scheduling calendar,
    queue maintenance, and continuous Instagram & Facebook publishing.
    """

    def __init__(self):
        self.storage = StorageManager()
        self.publisher = InstagramPublisher()
        self.fb_publisher = FacebookPublisher()
        self.notifier = Notifier()

    def generate_and_schedule_reel(self, scheduled_for: datetime) -> str:
        """
        Generates 1 complete Reel: content, video render, cloud upload, and schedules it.
        """
        post_id = f"post_{uuid.uuid4().hex[:12]}"

        # 1. Generate content
        content = generate_post_content()
        quote_id = content.get("id")
        quote = content["quote"]
        hook = content["hook"]
        category = content["category"]
        caption = content["caption"]
        hashtags = " ".join(content["hashtags"])
        cta = content["cta"]

        # Combined caption for Instagram
        full_caption = f"{hook}\n\n{quote}\n\n{caption}\n\n{cta}\n\n{hashtags}"

        # 2. Render 9:16 Reel Video
        video_path, cover_path = render_reel_video(
            post_id=post_id,
            quote=quote,
            hook=hook,
            category=category
        )

        # 3. Upload to Cloudflare R2 / Storage
        storage_url = self.storage.upload_video(video_path)

        # 4. Schedule in database
        scheduled_iso = scheduled_for.strftime("%Y-%m-%d %H:%M:%S")
        create_post(
            post_id=post_id,
            quote_id=quote_id,
            hook=hook,
            quote_text=quote,
            caption=full_caption,
            hashtags=hashtags,
            cta=cta,
            video_filename=video_path.name,
            video_local_path=str(video_path),
            status="scheduled",
            scheduled_for=scheduled_iso
        )

        if quote_id:
            mark_quote_used(quote_id)

        update_post(post_id, storage_url=storage_url)
        log_event("INFO", "scheduler", f"Scheduled post {post_id} for {scheduled_iso}")
        return post_id

    def schedule_batch(self, count: int = 14, interval_hours: int = 12) -> List[str]:
        """
        Generates and schedules a batch of Reels targeting peak Indian viewing times:
        Morning 08:30 AM IST and Night 10:00 PM IST.
        """
        # Find the latest scheduled post to append to
        with get_connection() as conn:
            row = conn.execute(
                "SELECT scheduled_for FROM posts WHERE status = 'scheduled' ORDER BY scheduled_for DESC LIMIT 1"
            ).fetchone()

        start_after = None
        if row and row["scheduled_for"]:
            start_after = datetime.strptime(row["scheduled_for"], "%Y-%m-%d %H:%M:%S")

        slots = get_next_ist_slots(count=count, start_after=start_after)

        created_post_ids = []
        for sched_time in slots:
            post_id = self.generate_and_schedule_reel(sched_time)
            created_post_ids.append(post_id)

        total_scheduled = get_scheduled_queue_count()
        self.notifier.notify_queue_refilled(count, total_scheduled)
        return created_post_ids

    def publish_due_reels(self) -> List[str]:
        """
        Pulls posts that are scheduled and due for publication, and publishes them
        simultaneously to both Instagram and Facebook.
        """
        due_posts = claim_due_posts(limit=2)
        published_ids = []

        for post in due_posts:
            post_id = post["id"]
            storage_url = post["storage_url"]
            caption = post["caption"]
            quote = post["quote_text"]
            hook = post["hook"]
            retry_count = post["retry_count"] or 0

            ig_media_id = None
            fb_video_id = None
            errors = []

            # Final duplicate guard for stale state/manual dispatch collisions
            try:
                if is_quote_text_already_published(quote) or self.publisher.has_recent_quote(quote, limit=40):
                    reason = "Duplicate guard blocked publish: quote already exists on Instagram/published history."
                    update_post(post_id, status="failed", retry_count=3, last_error=reason)
                    log_event("ERROR", "scheduler", f"{reason} post_id={post_id}")
                    self.notifier.notify_failure(post_id, reason)
                    continue
            except Exception as e:
                log_event("WARNING", "scheduler", f"Duplicate guard check failed for {post_id}: {e}. Continuing publish attempt.")

            # 1. Publish to Instagram
            try:
                ig_media_id = self.publisher.publish_reel(storage_url, caption)
                log_event("INFO", "scheduler", f"Instagram published for {post_id}: {ig_media_id}")
            except Exception as e:
                errors.append(f"IG: {str(e)}")

            # 2. Publish to Facebook Page simultaneously
            try:
                fb_video_id = self.fb_publisher.publish_video(storage_url, hook, caption)
                log_event("INFO", "scheduler", f"Facebook published for {post_id}: {fb_video_id}")
            except Exception as e:
                errors.append(f"FB: {str(e)}")

            # 3. Publish to Instagram & Facebook Stories automatically
            ig_story_id = None
            try:
                ig_story_id = self.publisher.publish_story(video_url=storage_url)
                log_event("INFO", "scheduler", f"Story published for {post_id}: {ig_story_id}")
            except Exception as e:
                log_event("WARNING", "scheduler", f"Story notice for {post_id}: {e}")

            now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

            if ig_media_id or fb_video_id:
                update_post(
                    post_id,
                    status="published",
                    published_at=now_iso,
                    ig_media_id=ig_media_id,
                    fb_post_id=fb_video_id,
                    fb_status="published" if fb_video_id else "failed",
                    last_error="; ".join(errors) if errors else None
                )

                # Mark quote as used in Master Google Sheet
                quote_id = post.get("quote_id")
                if quote_id:
                    try:
                        MasterQuoteLibrary().mark_quote_used(quote_id, post_id)
                    except Exception as e:
                        log_event("WARNING", "scheduler", f"Failed to mark quote {quote_id} in Google Sheet: {e}")

                self.notifier.notify_published(post_id, quote, f"IG:{ig_media_id} | FB:{fb_video_id}")
                published_ids.append(post_id)
            else:
                new_retry = retry_count + 1
                new_status = "failed" if new_retry >= 3 else "scheduled"
                err_summary = "; ".join(errors) if errors else "Unknown error"
                update_post(
                    post_id,
                    status=new_status,
                    retry_count=new_retry,
                    last_error=err_summary
                )
                self.notifier.notify_failure(post_id, err_summary)
                log_event("ERROR", "scheduler", f"Publishing failed for {post_id} (Attempt {new_retry}/3): {err_summary}")

        return published_ids

    def auto_refill_if_low(self, min_threshold: int = 40, refill_count: int = 50) -> Optional[List[str]]:
        """
        Ensures the queue never runs out. If fewer than min_threshold posts remain,
        generates and schedules refill_count new posts automatically.
        """
        current_count = get_scheduled_queue_count()
        if current_count < min_threshold:
            log_event("INFO", "scheduler", f"Queue is low ({current_count} posts < {min_threshold}). Refilling with {refill_count} posts...")
            return self.schedule_batch(count=refill_count)
        return None
