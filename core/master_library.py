import os
import csv
import io
import re
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

from config.settings import (
    BASE_DIR,
    GOOGLE_DRIVE_FOLDER_ID
)
from database.db import log_event

# Master Spreadsheet ID in Google Drive
MASTER_SHEET_ID_FILE = BASE_DIR / "data/master_sheet_id.txt"


def get_master_sheet_id() -> str:
    """Gets the Google Sheet ID from file or env."""
    env_id = os.getenv("GOOGLE_DRIVE_MASTER_SHEET_ID", "").strip()
    if env_id:
        return env_id
    if MASTER_SHEET_ID_FILE.exists():
        return MASTER_SHEET_ID_FILE.read_text().strip()
    return "1Xi2YJXYMYS7o0VcGxKQyRhecwV5bnI15fvoUUeWr-sI"


def get_drive_service():
    """Initializes Google Drive API service using OAuth credentials."""
    client_id = os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("GOOGLE_DRIVE_REFRESH_TOKEN", "").strip()

    if not (client_id and client_secret and refresh_token):
        return None

    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/drive"]
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _normalize_quote_text(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^\w\s]", "", text)
    return " ".join(text.split())


class MasterQuoteLibrary:
    """
    Unified Quote Database Manager.
    Reads and writes to the Master Google Sheet in Google Drive.
    Powers both the Instagram Automation Engine and the Words Mobile App.
    """

    def __init__(self):
        self.sheet_id = get_master_sheet_id()
        self.service = get_drive_service()

    def fetch_all_quotes(self) -> List[Dict[str, str]]:
        """
        Downloads all quotes live from the Master Google Sheet in Google Drive.
        """
        if not self.service or not self.sheet_id:
            return []

        try:
            csv_bytes = self.service.files().export(fileId=self.sheet_id, mimeType="text/csv").execute()
            csv_text = csv_bytes.decode("utf-8")
            reader = csv.DictReader(io.StringIO(csv_text))
            quotes = list(reader)
            log_event("INFO", "master_library", f"Fetched {len(quotes)} quotes from Master Google Sheet.")
            return quotes
        except Exception as e:
            log_event("ERROR", "master_library", f"Failed to fetch quotes from Google Sheet: {e}")
            return []

    def get_next_quote_for_reel(self) -> Optional[Dict[str, Any]]:
        """
        Pulls the next approved, unused quote for an upcoming Instagram Reel,
        strictly ensuring it is neither marked used in Google Sheets nor already queued/scheduled.
        """
        try:
            from database.db import get_connection
            with get_connection() as conn:
                scheduled_ids = {row[0] for row in conn.execute("SELECT quote_id FROM posts WHERE quote_id IS NOT NULL").fetchall()}
                published_or_queued_quotes = {
                    _normalize_quote_text(row[0])
                    for row in conn.execute("SELECT quote_text FROM posts WHERE quote_text IS NOT NULL").fetchall()
                    if row[0]
                }
        except Exception:
            scheduled_ids = set()
            published_or_queued_quotes = set()

        quotes = self.fetch_all_quotes()
        for q in quotes:
            qid = q.get("ID")
            approved = q.get("Approved_For_Reels", "").upper() == "TRUE"
            used = q.get("Used_On_IG", "").upper() == "TRUE"
            quote_text = (q.get("Quote") or "").strip()
            # Skip poisoned near-duplicate variants ("Honestly, ..." / "... — really.")
            lower_q = quote_text.lower()
            if lower_q.startswith("honestly,") or "— really" in lower_q or "-- really" in lower_q:
                continue
            is_known_quote = _normalize_quote_text(quote_text) in published_or_queued_quotes
            if approved and not used and qid not in scheduled_ids and not is_known_quote:
                return {
                    "id": qid,
                    "quote": quote_text,
                    "author": q.get("Author", "Words"),
                    "category": q.get("Category", "Mental toughness"),
                    "tone": q.get("Tone", "Direct"),
                    "hook": q.get("Hook") or "A quiet reminder for today."
                }
        return None

    def mark_quote_used(self, quote_id: str, ig_post_id: str) -> bool:
        """
        Updates the Google Sheet in Drive to mark a quote as used with timestamp.
        """
        quotes = self.fetch_all_quotes()
        if not quotes:
            return False

        updated = False
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        fieldnames = list(quotes[0].keys())
        if "Used_At" not in fieldnames:
            fieldnames.append("Used_At")
        if "IG_Post_ID" not in fieldnames:
            fieldnames.append("IG_Post_ID")

        for q in quotes:
            if q.get("ID") == quote_id:
                q["Used_On_IG"] = "TRUE"
                q["Used_At"] = now_str
                q["IG_Post_ID"] = ig_post_id
                updated = True
                break

        if updated:
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(quotes)

            media = MediaIoBaseUpload(io.BytesIO(output.getvalue().encode("utf-8")), mimetype="text/csv", resumable=False)
            self.service.files().update(fileId=self.sheet_id, media_body=media).execute()
            log_event("INFO", "master_library", f"Marked quote {quote_id} as used on IG in Master Google Sheet.")
            return True
        return False

    def sync_to_words_app(self, app_quotes_json_path: Path) -> int:
        """
        Compiles the approved Master Library from Google Drive directly into
        the Words mobile app's local JSON database bundle.
        """
        quotes = self.fetch_all_quotes()
        if not quotes:
            return 0

        app_items = []
        for q in quotes:
            if q.get("In_Words_App", "TRUE").upper() == "TRUE":
                app_items.append({
                    "id": q.get("ID"),
                    "text": q.get("Quote"),
                    "author": q.get("Author", "Anonymous"),
                    "category": q.get("Category", "General"),
                    "tags": q.get("Category", "").lower().replace(" ", "_"),
                    "intensity": 4,
                    "source": "master_library",
                    "is_active": 1
                })

        with open(app_quotes_json_path, "w", encoding="utf-8") as f:
            import json
            json.dump(app_items, f, indent=1, ensure_ascii=False)

        log_event("INFO", "master_library", f"Synced {len(app_items)} quotes to Words App at {app_quotes_json_path}")
        return len(app_items)

    def append_quotes(self, new_quotes: List[Dict[str, Any]]) -> int:
        """
        Appends a batch of newly crafted quotes to the Master Google Sheet in Google Drive.
        """
        if not self.service or not self.sheet_id or not new_quotes:
            return 0

        existing = self.fetch_all_quotes()
        fieldnames = ['ID', 'Quote', 'Author', 'Category', 'Tone', 'Hook', 'Approved_For_Reels', 'Used_On_IG', 'Used_At', 'In_Words_App', 'IG_Post_ID']

        # Determine next ID
        max_num = 0
        for q in existing:
            qid = q.get("ID", "")
            if qid.startswith("Q-"):
                try:
                    num = int(qid.split("-")[1])
                    if num > max_num:
                        max_num = num
                except (ValueError, IndexError):
                    pass

        rows_to_add = []
        for i, nq in enumerate(new_quotes, start=1):
            next_id = f"Q-{max_num + i:04d}"
            rows_to_add.append({
                "ID": next_id,
                "Quote": nq.get("quote", "").strip(),
                "Author": nq.get("author", "Words"),
                "Category": nq.get("category", "Mindset"),
                "Tone": nq.get("tone", "Direct"),
                "Hook": nq.get("hook", ""),
                "Approved_For_Reels": "TRUE",
                "Used_On_IG": "FALSE",
                "Used_At": "",
                "In_Words_App": "TRUE",
                "IG_Post_ID": ""
            })

        all_quotes = existing + rows_to_add
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_quotes)

        media = MediaIoBaseUpload(io.BytesIO(output.getvalue().encode("utf-8")), mimetype="text/csv", resumable=False)
        self.service.files().update(fileId=self.sheet_id, media_body=media).execute()
        log_event("INFO", "master_library", f"Appended {len(rows_to_add)} new quotes to Master Google Sheet. Total: {len(all_quotes)}")
        return len(rows_to_add)

    def replace_all_quotes(self, quotes: List[Dict[str, Any]]) -> int:
        """
        Replaces all rows in the Master Google Sheet with a clean, curated set.
        """
        if not self.service or not self.sheet_id:
            return 0

        fieldnames = ['ID', 'Quote', 'Author', 'Category', 'Tone', 'Hook', 'Approved_For_Reels', 'Used_On_IG', 'Used_At', 'In_Words_App', 'IG_Post_ID']
        rows = []
        for i, q in enumerate(quotes, start=1):
            rows.append({
                "ID": f"Q-{i:04d}",
                "Quote": q.get("quote", "").strip(),
                "Author": q.get("author", "Words"),
                "Category": q.get("category", "Mindset"),
                "Tone": q.get("tone", "Direct"),
                "Hook": q.get("hook", ""),
                "Approved_For_Reels": "TRUE",
                "Used_On_IG": "FALSE",
                "Used_At": "",
                "In_Words_App": "TRUE",
                "IG_Post_ID": ""
            })

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

        media = MediaIoBaseUpload(io.BytesIO(output.getvalue().encode("utf-8")), mimetype="text/csv", resumable=False)
        self.service.files().update(fileId=self.sheet_id, media_body=media).execute()
        log_event("INFO", "master_library", f"Replaced Master Google Sheet with {len(rows)} curated quotes.")
        return len(rows)

