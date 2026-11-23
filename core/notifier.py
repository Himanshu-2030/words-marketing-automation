import requests
from typing import Optional
from config.settings import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
from database.db import log_event


class Notifier:
    """
    Sends real-time alerts to Telegram (100% free push notifications to your phone)
    whenever a Reel publishes, fails, or when queue refills.
    """

    def __init__(self):
        self.bot_token = TELEGRAM_BOT_TOKEN
        self.chat_id = TELEGRAM_CHAT_ID
        self.is_configured = bool(self.bot_token and self.chat_id)

    def send_message(self, text: str) -> bool:
        """Sends a message via Telegram Bot API."""
        if not self.is_configured:
            return False

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False
        }

        try:
            resp = requests.post(url, json=payload, timeout=10)
            return resp.status_code == 200
        except Exception as e:
            log_event("WARNING", "notifier", f"Failed to send Telegram message: {e}")
            return False

    def notify_published(self, post_id: str, quote: str, media_id: str) -> None:
        """Sends notification when a Reel publishes successfully."""
        msg = (
            f"🚀 <b>Words Marketing Engine: Reel Published!</b>\n\n"
            f"<b>Quote:</b> “{quote}”\n"
            f"<b>Post ID:</b> <code>{post_id}</code>\n"
            f"<b>Meta Media ID:</b> <code>{media_id}</code>\n"
            f"<b>Status:</b> Live on Instagram"
        )
        self.send_message(msg)

    def notify_failure(self, post_id: str, error_message: str) -> None:
        """Sends notification when a publishing attempt fails."""
        msg = (
            f"⚠️ <b>Words Marketing Engine: Publishing Failed</b>\n\n"
            f"<b>Post ID:</b> <code>{post_id}</code>\n"
            f"<b>Error:</b> <code>{error_message}</code>\n"
            f"The engine will automatically retry in the next cycle."
        )
        self.send_message(msg)

    def notify_queue_refilled(self, new_count: int, total_scheduled: int) -> None:
        """Sends notification when new batch is generated."""
        msg = (
            f"✨ <b>Words Marketing Engine: Queue Refilled</b>\n\n"
            f"Generated <b>{new_count}</b> new Reels.\n"
            f"Total scheduled in calendar: <b>{total_scheduled}</b> Reels."
        )
        self.send_message(msg)
