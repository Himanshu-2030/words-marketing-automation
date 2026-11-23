import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from database.db import (
    get_connection,
    create_post,
    update_post,
    get_due_posts,
    get_scheduled_queue_count,
    mark_quote_used,
    log_event
)
from core.content_generator import generate_post_content
from core.video_renderer import render_reel_video
from core.storage_manager import StorageManager
from core.instagram_publisher import InstagramPublisher
from core.notifier import Notifier


class MarketingScheduler:
    """
    Orchestrates automated batch generation, scheduling calendar,
    queue maintenance, and continuous Instagram publishing.
    """

    def __init__(self):
        self.storage = StorageManager()
        self.publisher = InstagramPublisher()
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
        video_path = render_reel_video(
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
        Generates and schedules a batch of Reels spaced by interval_hours.
        E.g., count=14, interval_hours=12 schedules 1 week of content (2 reels per day).
        """
        # Find the latest scheduled post to append to
        with get_connection() as conn:
            row = conn.execute(
                "SELECT scheduled_for FROM posts WHERE status = 'scheduled' ORDER BY scheduled_for DESC LIMIT 1"
            ).fetchone()

        if row and row["scheduled_for"]:
            start_time = datetime.strptime(row["scheduled_for"], "%Y-%m-%d %H:%M:%S") + timedelta(hours=interval_hours)
        else:
            start_time = datetime.utcnow() + timedelta(minutes=10)

        created_post_ids = []
        for i in range(count):
            sched_time = start_time + timedelta(hours=i * interval_hours)
            post_id = self.generate_and_schedule_reel(sched_time)
            created_post_ids.append(post_id)

        total_scheduled = get_scheduled_queue_count()
        self.notifier.notify_queue_refilled(count, total_scheduled)
        return created_post_ids

    def publish_due_reels(self) -> List[str]:
        """
        Pulls posts that are scheduled and due for publication, and publishes them.
        Handles retries and error reporting.
        """
        due_posts = get_due_posts(limit=2)
        published_ids = []

        for post in due_posts:
            post_id = post["id"]
            storage_url = post["storage_url"]
            caption = post["caption"]
            quote = post["quote_text"]
            retry_count = post["retry_count"] or 0

            update_post(post_id, status="publishing")

            try:
                media_id = self.publisher.publish_reel(storage_url, caption)
                now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
                update_post(
                    post_id,
                    status="published",
                    published_at=now_iso,
                    ig_media_id=media_id,
                    last_error=None
                )
                self.notifier.notify_published(post_id, quote, media_id)
                published_ids.append(post_id)
                log_event("INFO", "scheduler", f"Post {post_id} published successfully! Media ID: {media_id}")

            except Exception as e:
                err_msg = str(e)
                new_retry = retry_count + 1
                new_status = "failed" if new_retry >= 3 else "scheduled"
                update_post(
                    post_id,
                    status=new_status,
                    retry_count=new_retry,
                    last_error=err_msg
                )
                self.notifier.notify_failure(post_id, err_msg)
                log_event("ERROR", "scheduler", f"Publishing failed for {post_id} (Attempt {new_retry}/3): {err_msg}")

        return published_ids

    def auto_refill_if_low(self, min_threshold: int = 5, refill_count: int = 14) -> Optional[List[str]]:
        """
        Ensures the queue never runs out. If fewer than min_threshold posts remain,
        generates and schedules refill_count new posts automatically.
        """
        current_count = get_scheduled_queue_count()
        if current_count < min_threshold:
            log_event("INFO", "scheduler", f"Queue is low ({current_count} posts < {min_threshold}). Refilling with {refill_count} posts...")
            return self.schedule_batch(count=refill_count)
        return None
