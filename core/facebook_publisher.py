import time
import requests
from typing import Dict, Any, Tuple, Optional
from config.settings import (
    FACEBOOK_PAGE_ID,
    FACEBOOK_ACCESS_TOKEN,
    INSTAGRAM_API_VERSION
)
from database.db import log_event


class FacebookPublisher:
    """
    Official Meta Facebook Graph API client for publishing Reels and Videos to a Facebook Page.
    Enables simultaneous cross-posting with Instagram.
    """

    def __init__(self):
        self.page_id = FACEBOOK_PAGE_ID
        self.access_token = FACEBOOK_ACCESS_TOKEN
        self.api_version = INSTAGRAM_API_VERSION
        self.base_url = f"https://graph.facebook.com/{self.api_version}"

    def is_configured(self) -> bool:
        """Returns True if Facebook credentials are set."""
        return bool(self.page_id and self.access_token)

    def verify_credentials(self) -> Tuple[bool, str]:
        """Tests the token against the Facebook Page."""
        if not self.is_configured():
            return False, "Facebook credentials (FACEBOOK_PAGE_ID or FACEBOOK_ACCESS_TOKEN) are not set."

        url = f"{self.base_url}/{self.page_id}"
        params = {
            "fields": "id,name,link",
            "access_token": self.access_token
        }

        try:
            resp = requests.get(url, params=params, timeout=15)
            data = resp.json()
            if resp.status_code == 200 and "id" in data:
                page_name = data.get("name", self.page_id)
                return True, f"Connected to Facebook Page: {page_name} (ID: {data['id']})"
            else:
                err = data.get("error", {}).get("message", resp.text)
                return False, f"Meta API Error: {err}"
        except Exception as e:
            return False, f"Connection failed: {str(e)}"

    def publish_video(self, video_url: str, title: str, description: str) -> str:
        """
        Publishes a vertical video (Reel) to the Facebook Page via the Graph API.
        Meta automatically detects 9:16 vertical video and surfaces it as a Facebook Reel.
        """
        if not self.is_configured():
            # In simulation / dry run mode
            simulated_id = f"simulated_fb_{int(time.time())}"
            log_event("INFO", "facebook_publisher", f"[DRY RUN] Simulated Facebook Reel publishing -> {simulated_id}")
            return simulated_id

        url = f"{self.base_url}/{self.page_id}/videos"
        payload = {
            "file_url": video_url,
            "title": title,
            "description": description,
            "access_token": self.access_token
        }

        resp = requests.post(url, data=payload, timeout=45)
        data = resp.json()

        if resp.status_code != 200 or "id" not in data:
            error = data.get("error", {})
            err_msg = f"Failed to publish Reel to Facebook Page: {error.get('message', resp.text)}"
            log_event("ERROR", "facebook_publisher", err_msg)
            raise RuntimeError(err_msg)

        video_id = data["id"]
        log_event("INFO", "facebook_publisher", f"Successfully published Reel to Facebook Page! Video ID: {video_id}")
        return video_id
