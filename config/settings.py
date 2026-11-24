import os
from pathlib import Path
from dotenv import load_dotenv

# Base Directory is repo root
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env if present
load_dotenv(BASE_DIR / ".env")

# 1. LLM API Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower().strip()
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-1.5-flash").strip()

# 2. Meta Instagram & Facebook Graph API Configuration
INSTAGRAM_ACCOUNT_ID = os.getenv("INSTAGRAM_ACCOUNT_ID", "").strip()
INSTAGRAM_ACCESS_TOKEN = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
FACEBOOK_PAGE_ID = os.getenv("FACEBOOK_PAGE_ID", "").strip()
FACEBOOK_ACCESS_TOKEN = os.getenv("FACEBOOK_ACCESS_TOKEN", "").strip() or INSTAGRAM_ACCESS_TOKEN
INSTAGRAM_API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v21.0").strip()

# 3. Storage Configuration (Google Drive as Primary, Cloudflare R2 as Optional Fallback)
STORAGE_PROVIDER = os.getenv("STORAGE_PROVIDER", "google_drive").lower().strip()

# Google Drive Storage Settings
GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON", "").strip()
GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE", "credentials/google_service_account.json").strip()
GOOGLE_DRIVE_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "").strip()
GOOGLE_DRIVE_AUDIO_FOLDER_ID = os.getenv("GOOGLE_DRIVE_AUDIO_FOLDER_ID", "1kH1IKlOB62xCZaVI290gGDRKNuVww_hF").strip()

# Cloudflare R2 Storage Settings (Optional)
CLOUDFLARE_R2_ACCOUNT_ID = os.getenv("CLOUDFLARE_R2_ACCOUNT_ID", "").strip()
CLOUDFLARE_R2_ACCESS_KEY_ID = os.getenv("CLOUDFLARE_R2_ACCESS_KEY_ID", "").strip()
CLOUDFLARE_R2_SECRET_ACCESS_KEY = os.getenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY", "").strip()
CLOUDFLARE_R2_BUCKET_NAME = os.getenv("CLOUDFLARE_R2_BUCKET_NAME", "words-marketing-reels").strip()
CLOUDFLARE_R2_PUBLIC_URL = os.getenv("CLOUDFLARE_R2_PUBLIC_URL", "").rstrip("/")

# 4. Telegram Notification Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# 5. App & Marketing Metadata
APP_NAME = os.getenv("APP_NAME", "Words")
APP_TAGLINE = os.getenv("APP_TAGLINE", "Wisdom and focus, right where you look.")
APP_PLAYSTORE_URL = os.getenv("APP_PLAYSTORE_URL", "https://play.google.com/store/apps/details?id=com.auren.words")
APP_WEBSITE_URL = os.getenv("APP_WEBSITE_URL", "https://words.auren.app")

# Video Specifications
VIDEO_WIDTH = int(os.getenv("VIDEO_WIDTH", "1080"))
VIDEO_HEIGHT = int(os.getenv("VIDEO_HEIGHT", "1920"))
VIDEO_FPS = int(os.getenv("VIDEO_FPS", "30"))
VIDEO_DURATION_SECONDS = int(os.getenv("VIDEO_DURATION_SECONDS", "7"))
VIDEO_BACKGROUND_COLOR = os.getenv("VIDEO_BACKGROUND_COLOR", "#000000")
VIDEO_TEXT_COLOR = os.getenv("VIDEO_TEXT_COLOR", "#FFFFFF")

# Asset Paths (Livvic Normal Italic as the Core Brand Typography)
LIVVIC_BOLD_ITALIC_PATH = BASE_DIR / "assets/fonts/Livvic-BoldItalic.ttf"
LIVVIC_ITALIC_PATH = BASE_DIR / "assets/fonts/Livvic-Italic.ttf"
LIVVIC_SEMIBOLD_ITALIC_PATH = BASE_DIR / "assets/fonts/Livvic-SemiBoldItalic.ttf"
LIVVIC_REGULAR_PATH = BASE_DIR / "assets/fonts/Livvic-Regular.ttf"
LIVVIC_BOLD_PATH = BASE_DIR / "assets/fonts/Livvic-Bold.ttf"

FONT_PATH = LIVVIC_ITALIC_PATH
BRAND_FONT_PATH = LIVVIC_SEMIBOLD_ITALIC_PATH
APP_ICON_PATH = BASE_DIR / os.getenv("APP_ICON_PATH", "assets/branding/app_icon.png")
AUDIO_PATH = BASE_DIR / "assets/audio/ambient_default.mp3"
FALLBACK_QUOTES_PATH = BASE_DIR / "fallback_content/curated_quotes.json"

# Database & Storage Directories
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "marketing.db"
VIDEOS_DIR = DATA_DIR / "videos"
TEMP_DIR = DATA_DIR / "temp"

# Ensure runtime directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)
