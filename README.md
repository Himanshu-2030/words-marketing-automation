# 🌌 Automated Instagram Marketing Engine for Words

A fully autonomous, 100% free cloud-based marketing engine built for **[Words — Daily Quotes & Widgets](https://play.google.com/store/apps/details?id=com.auren.words)**.

Designed to continuously generate, render, and publish high-impact motivational Instagram Reels completely independently of your MacBook, with **zero recurring software costs**.

---

## ⚡ Key Highlights & Architecture

```
                    ┌────────────────────────┐
                    │   Google Gemini API    │ (Free Tier)
                    │  (Structured Quotes)   │
                    └───────────┬────────────┘
                                │ (or 1,000-Quote Curated Fallback)
                                ▼
                    ┌────────────────────────┐
                    │   Deduplication Engine │ (Levenshtein + SQLite)
                    └───────────┬────────────┘
                                │
                                ▼
                    ┌────────────────────────┐
                    │ Python + FFmpeg Studio │ (1080x1920 9:16 Vertical Reel)
                    │ (Pillow + Custom Fonts)│ (App Branding + Smooth Transitions)
                    └───────────┬────────────┘
                                │
                                ▼
                    ┌────────────────────────┐
                    │   Cloudflare R2 Bucket │ (10GB Free Tier, Zero Egress Fees)
                    │  (Public MP4 Video URL)│
                    └───────────┬────────────┘
                                │
                                ▼
                    ┌────────────────────────┐
                    │ Official Meta Graph API│ (POST Container -> Poll -> Publish)
                    │  (Instagram Feed & Tab)│
                    └───────────┬────────────┘
                                │
                 ┌──────────────┴──────────────┐
                 ▼                             ▼
       ┌──────────────────┐          ┌───────────────────┐
       │ Telegram Alerts  │          │ Meta Insights API │
       │ (100% Free Push) │          │ (Analytics Sync)  │
       └──────────────────┘          └───────────────────┘
```

1. **Continuous Cloud Autonomy (Zero MacBook Dependence)**:
   - Powered by **GitHub Actions** cron triggers.
   - Workflow concurrency is serialized with a shared group to prevent overlapping runs and duplicate publishing.
   - Publish-time duplicate guards check both DB history and recent Instagram captions before posting.
   - Database state is maintained directly within the Git repository (`data/marketing.db`), eliminating the need for paid cloud databases.
   - When the scheduled queue runs low (<40 Reels), the engine automatically triggers self-refill (adds 50).

2. **Zero-Cost Creative Pipeline**:
   - **Content**: Google Gemini 1.5 Flash (Free Tier) / Groq LLaMA 3.1.
   - **Offline Resilience**: Built-in 1,000-quote fallback library from the Words app to guarantee uninterrupted posting even if APIs are unreachable.
   - **Video Rendering**: Programmatic FFmpeg rendering generating sleek 1080×1920 (9:16) typography Reels with subtle radial depth, dynamic font auto-scaling, and smooth fade transitions in **<0.5 seconds per Reel**.
   - **Audio (Copyright-Safe)**: Uses only owned vault tracks (Google Drive/Local), rotates recently-used tracks to reduce repetition, and tone-weights selection toward melodic/cinematic/warm tracks while avoiding overly aggressive moods. Also applies varied mastering styles (`normal`, `subtle_reverb`, `slowed_reverb`) for fresher output. Optional curation lock: if `data/audio_approved_tracks.txt` exists, only listed track filenames are used.
   - **Storage**: Cloudflare R2 (10GB free tier, zero bandwidth fees).
   - **Publishing**: Official Meta Instagram Graph API (Reels container creation, status polling, and publishing).
   - **Notifications**: Instant phone push notifications via free Telegram Bot API.

---

## 📁 Repository Structure

```
.
├── .github/workflows/
│   ├── publish_reels.yml       # Scheduled cron + manual dispatch to publish due Reels
│   ├── generate_batch.yml      # Batch generator to prepare weeks of content
│   └── sync_analytics.yml      # Syncs reel views, reach, and engagement
├── assets/
│   ├── branding/               # Words app icon and visual marks
│   ├── fonts/                  # Georgia, DinAlternate, BigCaslon (matching Words app)
│   └── audio/                  # Ambient binaural / royalty-free audio
├── config/
│   ├── settings.py             # Configuration & environment variables
│   └── prompts.py              # Brand voice instructions and LLM schemas
├── core/
│   ├── content_generator.py    # LLM API caller + curated fallback queue
│   ├── deduplicator.py         # Fuzzy matching & duplicate detection
│   ├── video_renderer.py       # FFmpeg 9:16 video rendering engine
│   ├── storage_manager.py      # Cloudflare R2 / S3 client
│   ├── instagram_publisher.py  # Meta Instagram Graph API publisher
│   ├── scheduler.py            # Publishing calendar & queue controller
│   ├── notifier.py             # Free Telegram alert sender
│   └── analytics.py            # Meta Insights metrics collector
├── data/
│   ├── marketing.db            # SQLite persistent state (Git-backed)
│   └── videos/                 # Rendered video outputs (git-ignored)
├── database/
│   ├── db.py                   # Relational query interface
│   └── schema.sql              # Schema for quotes, posts, analytics, logs
├── fallback_content/
│   └── curated_quotes.json     # 1,000 original curated quotes
├── scripts/
│   ├── verify_setup.py         # Diagnostics script to test credentials & tools
│   ├── test_pipeline.py        # End-to-end dry run test
│   ├── generate_batch.py       # CLI to generate N advance reels
│   ├── publish_due.py          # CLI to publish ready reels & refill queue
│   └── sync_metrics.py         # CLI to sync insights
├── .env.example                # Template for credentials
├── requirements.txt            # Python dependencies
└── README.md
```

---

## 🛠️ Free Cloud Services Setup Guide

To run this engine 100% free without spending a single penny, configure these 3 free services:

### 1. Google Gemini API (100% Free)
1. Go to [Google AI Studio](https://aistudio.google.com/).
2. Click **Get API key** and create a key.
3. Save it as `GEMINI_API_KEY`.
*(Note: If omitted, the engine will still run using the offline 1,000-quote library!)*

---

### 2. Google Drive API Storage (Primary - 100% Free 15GB Tier)
Replaces Cloudflare R2 as our primary video hosting engine.

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g. `Words-Marketing-Engine`).
3. In the search bar, search for **Google Drive API** and click **Enable**.
4. Go to **IAM & Admin** -> **Service Accounts** -> Click **Create Service Account**:
   - Name: `words-marketing-uploader`
   - Role: `Editor` or `Owner`.
5. Click on the created service account -> Go to the **Keys** tab -> **Add Key** -> **Create new key** -> Select **JSON**.
   - Download the JSON file (e.g. save to `credentials/google_service_account.json` locally, or copy its raw JSON text into GitHub Secrets as `GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON`).
6. *(Recommended)* Open your Google Drive in your browser, create a folder named `Words_Marketing_Reels`, click **Share**, and share it with the service account email (e.g. `words-marketing-uploader@...iam.gserviceaccount.com`) as **Editor**. Copy the folder ID from the URL (the string after `/folders/...`).
7. Add to your `.env` or GitHub Secrets:
   - `STORAGE_PROVIDER=google_drive`
   - `GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON=<raw_json_string>`
   - `GOOGLE_DRIVE_FOLDER_ID=<folder_id>`

---

### 3. Alternative: Cloudflare R2 Storage (Optional Fallback)

### 3. Meta Instagram Graph API (Official Publishing)
1. Ensure your Instagram account is switched to a **Professional / Creator Account**.
2. Link your Instagram account to a Facebook Page (Settings -> Linked Accounts).
3. Go to [Meta for Developers](https://developers.facebook.com/) and click **Create App** (type: Business).
4. Add the **Instagram Graph API** product.
5. In Graph API Explorer:
   - Select your App.
   - Permissions needed: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
   - Generate a User Access Token.
   - Exchange it for a **Long-Lived Access Token** (valid for 60 days, auto-refreshable) using:
     ```bash
     curl -i -X GET "https://graph.facebook.com/oauth/access_token?grant_type=fb_exchange_token&client_id={app-id}&client_secret={app-secret}&fb_exchange_token={short-lived-token}"
     ```
6. Get your Instagram Business Account ID:
   ```bash
   curl -i -X GET "https://graph.facebook.com/v21.0/me/accounts?access_token={token}"
   # Then:
   curl -i -X GET "https://graph.facebook.com/v21.0/{page-id}?fields=instagram_business_account&access_token={token}"
   ```
7. Note down `INSTAGRAM_ACCOUNT_ID` and `INSTAGRAM_ACCESS_TOKEN`.

---

### 4. Telegram Notifications (Optional, Free Alerts)
1. Message `@BotFather` on Telegram and type `/newbot` to get a `TELEGRAM_BOT_TOKEN`.
2. Send `/start` to your new bot, then message `@userinfobot` to get your numeric `TELEGRAM_CHAT_ID`.

---

## 🚀 Deployment to GitHub Actions (Run Fully Autonomous)

1. Push this repository to your private GitHub repo.
2. In your GitHub repository, go to **Settings** -> **Secrets and variables** -> **Actions**.
3. Under **Repository secrets**, click **New repository secret** and add:
   - `GEMINI_API_KEY`
   - `INSTAGRAM_ACCOUNT_ID`
   - `INSTAGRAM_ACCESS_TOKEN`
   - `CLOUDFLARE_R2_ACCOUNT_ID`
   - `CLOUDFLARE_R2_ACCESS_KEY_ID`
   - `CLOUDFLARE_R2_SECRET_ACCESS_KEY`
   - `CLOUDFLARE_R2_BUCKET_NAME`
   - `CLOUDFLARE_R2_PUBLIC_URL`
   - `TELEGRAM_BOT_TOKEN` (optional)
   - `TELEGRAM_CHAT_ID` (optional)
4. Go to **Settings** -> **Actions** -> **General** -> **Workflow permissions** -> Select **Read and write permissions** (so the bot can persist the SQLite state back to git).
5. Done! The workflow `publish_reels.yml` will automatically run on schedule twice a day. You can close your laptop and never look back.

---

## 💻 Local CLI Usage (MacBook Administration)

You can run diagnostics and test everything locally:

```bash
# 1. Activate environment
source venv/bin/activate

# 2. Run system diagnostics
python scripts/verify_setup.py

# 3. Run full dry-run test (renders video, verifies pipeline)
python scripts/test_pipeline.py

# 4. Generate 50 advance Reels (high-buffer mode)
python scripts/generate_batch.py --count 50 --interval 12

# 5. Check and publish any due Reels
python scripts/publish_due.py

# 6. Sync Instagram insights
python scripts/sync_metrics.py
```
