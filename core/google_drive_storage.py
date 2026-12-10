import os
import json
import warnings
import requests
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

# Suppress python version warnings from google libraries
warnings.filterwarnings("ignore", category=FutureWarning)

from config.settings import (
    GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON,
    GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE,
    GOOGLE_DRIVE_FOLDER_ID,
    BASE_DIR
)
from database.db import log_event

# Google API libraries
try:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    GOOGLE_CLIENT_AVAILABLE = True
except ImportError:
    GOOGLE_CLIENT_AVAILABLE = False


class GoogleDriveStorage:
    """
    Manages automated video upload and public hosting using Google Drive API v3.
    Replaces Cloudflare R2 as the primary media storage provider.
    """

    SCOPES = ["https://www.googleapis.com/auth/drive"]

    def __init__(self):
        self.service = None
        self.folder_id = GOOGLE_DRIVE_FOLDER_ID
        self._init_service()

    def _init_service(self):
        """Initializes the Google Drive API v3 service using OAuth credentials or Service Account."""
        if not GOOGLE_CLIENT_AVAILABLE:
            log_event("WARNING", "google_drive", "Google client libraries not installed.")
            return

        creds = None

        # 1. OAuth2 User Credentials with Refresh Token (Personal Drive 15GB Quota)
        client_id = os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
        client_secret = os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
        refresh_token = os.getenv("GOOGLE_DRIVE_REFRESH_TOKEN", "").strip()

        if client_id and client_secret and refresh_token:
            try:
                from google.oauth2.credentials import Credentials
                temp_creds = Credentials(
                    None,
                    refresh_token=refresh_token,
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=client_id,
                    client_secret=client_secret,
                    scopes=self.SCOPES
                )
                temp_creds.refresh(Request())
                creds = temp_creds
                log_event("INFO", "google_drive", "Using OAuth2 User Credentials for Google Drive.")
            except Exception as e:
                log_event("WARNING", "google_drive", f"OAuth2 refresh failed ({e}); falling back to Service Account.")
                creds = None

        # 2. Check raw JSON string in environment variable (Service Account)
        if creds is None and GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON:
            try:
                info = json.loads(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON)
                creds = service_account.Credentials.from_service_account_info(info, scopes=self.SCOPES)
            except Exception as e:
                log_event("ERROR", "google_drive", f"Failed to parse GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON: {e}")

        # 3. Check local file path (Service Account)
        if creds is None and GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE:
            file_path = Path(GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE)
            if not file_path.is_absolute():
                file_path = BASE_DIR / file_path
            if file_path.exists():
                try:
                    creds = service_account.Credentials.from_service_account_file(str(file_path), scopes=self.SCOPES)
                except Exception as e:
                    log_event("ERROR", "google_drive", f"Failed to load service account file {file_path}: {e}")

        if creds:
            try:
                self.service = build("drive", "v3", credentials=creds, cache_discovery=False)
                log_event("INFO", "google_drive", "Google Drive API service initialized successfully.")
            except Exception as e:
                log_event("ERROR", "google_drive", f"Failed to build Google Drive service: {e}")

    def is_configured(self) -> bool:
        """Returns True if Google Drive API credentials are authenticated."""
        return self.service is not None

    def upload_video(self, local_path: Path, filename: Optional[str] = None) -> str:
        """
        Uploads an MP4 video file to Google Drive, sets permissions to public reader,
        and returns the direct streaming URL compatible with Meta's Instagram Graph API.
        """
        if not filename:
            filename = local_path.name

        if not self.is_configured():
            # Simulated mode for local testing without credentials
            simulated_id = f"simulated_gdrive_{local_path.stem}"
            simulated_url = f"https://lh3.googleusercontent.com/d/{simulated_id}"
            log_event("INFO", "google_drive", f"[SIMULATION] Google Drive upload simulated -> {simulated_url}")
            return simulated_url

        try:
            # 1. File metadata
            file_metadata = {
                "name": filename,
                "mimeType": "video/mp4"
            }
            if self.folder_id:
                file_metadata["parents"] = [self.folder_id]

            # 2. Media upload with resumable stream
            media = MediaFileUpload(
                str(local_path),
                mimetype="video/mp4",
                resumable=True
            )

            # 3. Create file in Google Drive
            file = self.service.files().create(
                body=file_metadata,
                media_body=media,
                fields="id, name, webViewLink, webContentLink"
            ).execute()

            file_id = file.get("id")
            log_event("INFO", "google_drive", f"Uploaded {filename} to Google Drive (File ID: {file_id})")

            # 4. Make file publicly accessible to 'anyone' with role 'reader'
            self.service.permissions().create(
                fileId=file_id,
                body={"type": "anyone", "role": "reader"},
                fields="id"
            ).execute()

            # 5. Build Direct Streaming URLs
            # Google's direct usercontent download endpoint provides direct byte streaming for public files:
            direct_url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download"

            log_event("INFO", "google_drive", f"Set public permission. Direct stream URL: {direct_url}")
            return direct_url

        except Exception as e:
            err_msg = f"Google Drive upload failed for {filename}: {str(e)}"
            log_event("ERROR", "google_drive", err_msg)
            raise RuntimeError(err_msg)

    def test_direct_url_for_meta(self, url: str) -> Tuple[bool, str]:
        """
        Simulates Meta's Instagram Reel ingestion crawler (facebookexternalhit/1.1)
        by requesting HTTP Range bytes from the URL and checking headers.
        """
        headers = {
            "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
            "Range": "bytes=0-1024"
        }
        try:
            resp = requests.get(url, headers=headers, allow_redirects=True, timeout=10, stream=True)
            content_type = resp.headers.get("Content-Type", "")
            status_code = resp.status_code

            if status_code in (200, 206) and "video" in content_type:
                return True, f"Valid video stream (Status: {status_code}, Content-Type: {content_type})"
            else:
                return False, f"Unexpected response from Drive URL (Status: {status_code}, Content-Type: {content_type})"
        except Exception as e:
            return False, f"Connection failed: {str(e)}"
