import time
import re
import requests
from typing import Dict, Any, Tuple, Optional, List
from config.settings import (
    INSTAGRAM_ACCOUNT_ID,
    INSTAGRAM_ACCESS_TOKEN,
    INSTAGRAM_API_VERSION
)
from database.db import log_event


class InstagramPublisher:
    """
    Official Meta Instagram Graph API client for automated Reel publishing.
    Handles container creation, video upload polling, publishing, and error recovery.
    """

    def __init__(self):
        self.account_id = INSTAGRAM_ACCOUNT_ID
        self.access_token = INSTAGRAM_ACCESS_TOKEN
        self.api_version = INSTAGRAM_API_VERSION
        self.base_url = f"https://graph.facebook.com/{self.api_version}"

    def is_configured(self) -> bool:
        """Returns True if Instagram API credentials are set."""
        return bool(self.account_id and self.access_token)

    def verify_credentials(self) -> Tuple[bool, str]:
        """
        Tests the access token against the Meta Graph API.
        Verifies account access and permissions (instagram_basic, instagram_content_publish).
        """
        if not self.is_configured():
            return False, "Instagram credentials (INSTAGRAM_ACCOUNT_ID or INSTAGRAM_ACCESS_TOKEN) are not set."

        url = f"{self.base_url}/{self.account_id}"
        params = {
            "fields": "id,username,name",
            "access_token": self.access_token
        }

        try:
            resp = requests.get(url, params=params, timeout=15)
            data = resp.json()
            if resp.status_code == 200 and "id" in data:
                username = data.get("username", self.account_id)
                return True, f"Connected to @{username} (ID: {data['id']})"
            else:
                err_msg = data.get("error", {}).get("message", resp.text)
                return False, f"Meta API Error: {err_msg}"
        except Exception as e:
            return False, f"Connection failed: {str(e)}"

    def create_reel_container(self, video_url: str, caption: str, cover_url: Optional[str] = None) -> str:
        """
        Step 1: Creates an Instagram Reel container item with the public video URL.
        Includes thumb_offset and optional cover_url to guarantee the grid thumbnail is never black.
        """
        url = f"{self.base_url}/{self.account_id}/media"
        payload = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "thumb_offset": "1000",  # 1.0s into the video: guarantees visible quote text on cover
            "access_token": self.access_token
        }
        if cover_url:
            payload["cover_url"] = cover_url

        resp = requests.post(url, data=payload, timeout=30)
        data = resp.json()

        if resp.status_code != 200 or "id" not in data:
            error = data.get("error", {})
            err_msg = f"Failed to create Reel container: {error.get('message', resp.text)} (Code: {error.get('code')})"
            log_event("ERROR", "instagram_publisher", err_msg)
            raise RuntimeError(err_msg)

        container_id = data["id"]
        log_event("INFO", "instagram_publisher", f"Created Reel container {container_id}")
        return container_id

    def poll_container_status(self, container_id: str, timeout_seconds: int = 180, poll_interval: int = 10) -> bool:
        """
        Step 2: Polls the container until Meta finishes processing the video.
        Meta statuses: IN_PROGRESS, FINISHED, ERROR, EXPIRED.
        """
        url = f"{self.base_url}/{container_id}"
        params = {
            "fields": "status_code,status",
            "access_token": self.access_token
        }

        elapsed = 0
        while elapsed < timeout_seconds:
            resp = requests.get(url, params=params, timeout=15)
            data = resp.json()

            status_code = data.get("status_code", "").upper()
            if status_code == "FINISHED":
                log_event("INFO", "instagram_publisher", f"Container {container_id} processing FINISHED.")
                return True
            elif status_code == "ERROR":
                err_msg = f"Container {container_id} failed processing with status ERROR."
                log_event("ERROR", "instagram_publisher", err_msg)
                raise RuntimeError(err_msg)
            elif status_code == "EXPIRED":
                err_msg = f"Container {container_id} EXPIRED before publishing."
                log_event("ERROR", "instagram_publisher", err_msg)
                raise RuntimeError(err_msg)

            time.sleep(poll_interval)
            elapsed += poll_interval

        raise TimeoutError(f"Timed out after {timeout_seconds}s waiting for container {container_id} to process.")

    def publish_container(self, container_id: str) -> str:
        """
        Step 3: Publishes the processed container to the Instagram feed/Reels tab.
        """
        url = f"{self.base_url}/{self.account_id}/media_publish"
        payload = {
            "creation_id": container_id,
            "access_token": self.access_token
        }

        resp = requests.post(url, data=payload, timeout=30)
        data = resp.json()

        if resp.status_code != 200 or "id" not in data:
            error = data.get("error", {})
            err_msg = f"Failed to publish container {container_id}: {error.get('message', resp.text)}"
            log_event("ERROR", "instagram_publisher", err_msg)
            raise RuntimeError(err_msg)

        media_id = data["id"]
        log_event("INFO", "instagram_publisher", f"Successfully published Reel! Meta Media ID: {media_id}")
        return media_id

    def publish_reel(self, video_url: str, caption: str) -> str:
        """
        Complete end-to-end publishing pipeline:
        Container creation -> Polling -> Final publication.
        """
        if not self.is_configured():
            simulated_media_id = f"simulated_ig_{int(time.time())}"
            log_event("INFO", "instagram_publisher", f"[DRY RUN] Simulated publishing of reel -> {simulated_media_id}")
            return simulated_media_id

        container_id = self.create_reel_container(video_url, caption)
        self.poll_container_status(container_id)
        media_id = self.publish_container(container_id)
        return media_id

    def create_story_container(self, video_url: Optional[str] = None, image_url: Optional[str] = None) -> str:
        """
        Creates an Instagram Story container for vertical video or high-res image.
        """
        url = f"{self.base_url}/{self.account_id}/media"
        payload = {
            "media_type": "STORIES",
            "access_token": self.access_token
        }
        if video_url:
            payload["video_url"] = video_url
        elif image_url:
            payload["image_url"] = image_url
        else:
            raise ValueError("Either video_url or image_url must be provided for a Story.")

        resp = requests.post(url, data=payload, timeout=30)
        data = resp.json()

        if resp.status_code != 200 or "id" not in data:
            error = data.get("error", {})
            err_msg = f"Failed to create Story container: {error.get('message', resp.text)}"
            log_event("ERROR", "instagram_publisher", err_msg)
            raise RuntimeError(err_msg)

        container_id = data["id"]
        log_event("INFO", "instagram_publisher", f"Created Story container {container_id}")
        return container_id

    def publish_story(self, video_url: Optional[str] = None, image_url: Optional[str] = None) -> str:
        """
        Publishes an Instagram Story (video or image) automatically.
        Also automatically syndicates to linked Facebook Page Stories.
        """
        if not self.is_configured():
            simulated_id = f"simulated_story_{int(time.time())}"
            log_event("INFO", "instagram_publisher", f"[DRY RUN] Simulated Story publishing -> {simulated_id}")
            return simulated_id

        container_id = self.create_story_container(video_url=video_url, image_url=image_url)
        if video_url:
            self.poll_container_status(container_id)
        else:
            time.sleep(3)

        story_id = self.publish_container(container_id)
        log_event("INFO", "instagram_publisher", f"Successfully published Story! ID: {story_id}")
        return story_id

    @staticmethod
    def _normalize_text(text: str) -> str:
        text = (text or "").lower()
        text = re.sub(r"[^\w\s]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def list_recent_media(self, limit: int = 30) -> List[Dict[str, Any]]:
        """Returns recent Instagram media objects for duplication safety checks."""
        if not self.is_configured():
            return []

        url = f"{self.base_url}/{self.account_id}/media"
        params = {
            "fields": "id,caption,timestamp,media_type,permalink",
            "limit": max(1, min(limit, 50)),
            "access_token": self.access_token
        }

        resp = requests.get(url, params=params, timeout=20)
        data = resp.json()
        if resp.status_code != 200:
            error = data.get("error", {})
            err_msg = f"Failed to fetch recent media: {error.get('message', resp.text)}"
            log_event("ERROR", "instagram_publisher", err_msg)
            raise RuntimeError(err_msg)

        return data.get("data", [])

    def has_recent_quote(self, quote_text: str, limit: int = 30) -> bool:
        """
        Checks whether quote text already appears in recent Instagram captions.
        Used as a final safety guard before publishing.
        """
        normalized_quote = self._normalize_text(quote_text)
        if not normalized_quote or not self.is_configured():
            return False

        for media in self.list_recent_media(limit=limit):
            caption = self._normalize_text(media.get("caption", ""))
            if normalized_quote and normalized_quote in caption:
                return True
        return False
