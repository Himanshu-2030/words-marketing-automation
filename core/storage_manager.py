import os
import boto3
from botocore.config import Config
from pathlib import Path
from typing import Optional

from config.settings import (
    STORAGE_PROVIDER,
    CLOUDFLARE_R2_ACCOUNT_ID,
    CLOUDFLARE_R2_ACCESS_KEY_ID,
    CLOUDFLARE_R2_SECRET_ACCESS_KEY,
    CLOUDFLARE_R2_BUCKET_NAME,
    CLOUDFLARE_R2_PUBLIC_URL
)
from core.google_drive_storage import GoogleDriveStorage
from database.db import log_event


class StorageManager:
    """
    Unified Media Storage Manager.
    Primary: Google Drive API (15GB Free Tier, Direct Stream CDN URLs)
    Secondary / Fallback: Cloudflare R2 or Local Simulation
    """

    def __init__(self):
        self.provider = STORAGE_PROVIDER
        self.gdrive = None
        self.s3_client = None

        if self.provider == "google_drive":
            self.gdrive = GoogleDriveStorage()

        elif self.provider == "cloudflare_r2" and CLOUDFLARE_R2_ACCOUNT_ID and CLOUDFLARE_R2_ACCESS_KEY_ID:
            endpoint_url = f"https://{CLOUDFLARE_R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
            self.s3_client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=CLOUDFLARE_R2_ACCESS_KEY_ID,
                aws_secret_access_key=CLOUDFLARE_R2_SECRET_ACCESS_KEY,
                config=Config(signature_version="s3v4")
            )

    def upload_video(self, local_path: Path, object_name: Optional[str] = None) -> str:
        """
        Uploads a video to the configured storage provider (Google Drive by default).
        Returns the publicly accessible direct URL for Meta Instagram Reels ingestion.
        """
        if not object_name:
            object_name = local_path.name

        # 1. Google Drive Storage (Primary)
        if self.provider == "google_drive":
            if not self.gdrive:
                self.gdrive = GoogleDriveStorage()
            return self.gdrive.upload_video(local_path, filename=object_name)

        # 2. Cloudflare R2 Storage (Alternative)
        if self.provider == "cloudflare_r2" and self.s3_client:
            try:
                self.s3_client.upload_file(
                    str(local_path),
                    CLOUDFLARE_R2_BUCKET_NAME,
                    object_name,
                    ExtraArgs={"ContentType": "video/mp4"}
                )

                if CLOUDFLARE_R2_PUBLIC_URL:
                    public_url = f"{CLOUDFLARE_R2_PUBLIC_URL}/{object_name}"
                else:
                    public_url = f"https://{CLOUDFLARE_R2_BUCKET_NAME}.r2.dev/{object_name}"

                log_event("INFO", "storage_manager", f"Uploaded {local_path.name} to R2 -> {public_url}")
                return public_url
            except Exception as e:
                log_event("ERROR", "storage_manager", f"Cloudflare R2 upload failed: {str(e)}")
                raise

        # 3. Fallback / Simulated mode when testing locally before credentials are added
        simulated_url = f"https://simulated-storage.words.auren.app/{object_name}"
        log_event("INFO", "storage_manager", f"Using simulated storage URL (storage credentials not set): {simulated_url}")
        return simulated_url
