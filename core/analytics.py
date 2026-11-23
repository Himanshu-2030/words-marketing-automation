import requests
from typing import Dict, Any, List, Optional
from config.settings import (
    INSTAGRAM_ACCESS_TOKEN,
    INSTAGRAM_API_VERSION
)
from database.db import (
    get_connection,
    record_analytics,
    log_event
)


class AnalyticsTracker:
    """
    Syncs performance metrics (views, reach, likes, comments, shares, saved)
    from Instagram Graph API for published Reels to inform content optimization.
    """

    def __init__(self):
        self.access_token = INSTAGRAM_ACCESS_TOKEN
        self.api_version = INSTAGRAM_API_VERSION
        self.base_url = f"https://graph.facebook.com/{self.api_version}"

    def sync_post_metrics(self, post_id: str, ig_media_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetches insights for a single published Instagram Reel.
        """
        if not self.access_token or not ig_media_id or ig_media_id.startswith("simulated_"):
            return None

        url = f"{self.base_url}/{ig_media_id}/insights"
        params = {
            "metric": "plays,reach,saved,shares,comments,likes",
            "access_token": self.access_token
        }

        try:
            resp = requests.get(url, params=params, timeout=15)
            data = resp.json()
            if resp.status_code == 200 and "data" in data:
                metrics = {}
                for item in data.get("data", []):
                    name = item.get("name")
                    values = item.get("values", [{}])[0].get("value", 0)
                    metrics[name] = values

                views = metrics.get("plays", 0)
                reach = metrics.get("reach", 0)
                likes = metrics.get("likes", 0)
                comments = metrics.get("comments", 0)
                shares = metrics.get("shares", 0)
                saved = metrics.get("saved", 0)

                record_analytics(
                    post_id=post_id,
                    ig_media_id=ig_media_id,
                    views=views,
                    reach=reach,
                    likes=likes,
                    comments=comments,
                    shares=shares,
                    saved=saved
                )
                log_event("INFO", "analytics", f"Synced metrics for {post_id}: {views} views, {reach} reach, {likes} likes")
                return metrics
            else:
                err = data.get("error", {}).get("message", resp.text)
                log_event("WARNING", "analytics", f"Failed to sync insights for {ig_media_id}: {err}")
        except Exception as e:
            log_event("ERROR", "analytics", f"Analytics sync failed for {ig_media_id}: {e}")

        return None

    def sync_all_published(self, limit: int = 25) -> int:
        """
        Syncs insights for all recent published reels.
        """
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, ig_media_id FROM posts
                WHERE status = 'published' AND ig_media_id IS NOT NULL
                ORDER BY published_at DESC LIMIT ?
                """,
                (limit,)
            ).fetchall()

        synced_count = 0
        for row in rows:
            res = self.sync_post_metrics(row["id"], row["ig_media_id"])
            if res:
                synced_count += 1
        return synced_count
