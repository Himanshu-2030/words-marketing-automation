# Words — Autonomous Cloud Marketing Engine

A 100% free, zero-touch organic marketing system for **[Words — Daily Quotes & Widgets](https://play.google.com/store/apps/details?id=com.auren.words)** (`@wordsofficialapp` on Instagram, `WordsApp` on Facebook).

Designed to run completely independently in the cloud (even when your MacBook is turned off), while using your Apple Silicon MacBook as an optional local **ACE-Step 1.5** Suno-class AI music studio.

---

## Architecture Overview

```
┌───────────────────────────┐
│      cron-job.org         │  External cloud timer (every 3 hours, 99.99% uptime)
└─────────────┬─────────────┘  Pings GitHub REST API (/dispatches)
              ▼
┌───────────────────────────┐
│   GitHub Actions Runner   │  Runs scripts/publish_due.py
│  (publish_reels.yml)      │  Auto-refills queue when < 5 posts remain
└─────────────┬─────────────┘
              │
    ┌─────────┴──────────┐
    ▼                    ▼
┌───────────────────┐  ┌──────────────────────────────────────┐
│  Google Drive API │  │          Meta Graph API v21.0        │
│                   │  │                                      │
│ • Marketing Reels │  │ • Instagram Reels (@wordsofficialapp)│
│ • Audio Vault     │  │ • Instagram Stories (auto-syncs FB)  │
│ • Master Quotes   │  │ • Facebook Page Reels (WordsApp)     │
│ • SYSTEM_STATUS   │  └──────────────────────────────────────┘
└───────────────────┘
```

---

## How Each Subsystem Works

### 1. Cloud Scheduling & Publishing (`cron-job.org` + GitHub Actions)
- **Why `cron-job.org`?** GitHub's native `on: schedule` cron can be delayed or dropped on free/private queues. `cron-job.org` sends an authenticated `POST` request every **3 hours** to GitHub's `workflow_dispatch` endpoint, waking the runner in ~1 second.
- **Organic Human Posting Times (`core/scheduler.py`):**
  - Posts **2 Reels/day** at randomized human minutes (`get_next_ist_slots`).
  - **Avoids early mornings** (`8:00 AM` / `9:00 AM` IST).
  - Targets **Midday/Evening** (`11 AM`, `12 PM`, `2 PM`, `6 PM`, `7 PM` IST) and **mostly Late Night** (`10 PM` / `11 PM` IST).
- **Simultaneous Multi-Platform Publishing (`scripts/publish_due.py`):**
  - Publishes native 1080×1920 Reel to **Instagram** (`@wordsofficialapp`).
  - Publishes native 1080×1920 video to **Facebook Page** (`WordsApp`).
  - Publishes to **Instagram Stories** (`media_type: "STORIES"`), which auto-syncs to **Facebook Stories** via Meta Accounts Center.
  - Marks the quote `Used_On_IG = TRUE` in the Master Google Sheet.
  - Updates `SYSTEM_STATUS.md` (repo) and `SYSTEM_STATUS.txt` (Google Drive mobile status card).
- **Repo Visibility & Actions Minutes:**
  - **Public repo:** Unlimited free GitHub Actions minutes.
  - **Private repo:** 2,000 free minutes/month (~60 min/month used at every-3-hours schedule, ~15–25s per check). All secrets stay encrypted in GitHub Secrets regardless of visibility.

---

### 2. Video Rendering & Typography (`core/video_renderer.py`)
- **Canvas:** Pure OLED black (`#000000`), 1080×1920 (9:16), 30 FPS, 7 seconds.
- **Typography:** **Livvic Normal Italic** (`assets/fonts/Livvic-Italic.ttf`), pure white (`#FFFFFF`), creative layouts (`hero_word`, `two_stanza`, `left_editorial`).
- **Safe Margins:** `130px` left margin, `240px` right margin (`710px` max column width) so text never collides with Instagram Reels' right-side Like/Comment/Share buttons. Vertical anchor `+80px` below center for natural eye focus.
- **Seamless Infinite Loop:** Frame 0 starts immediately with crisp quote text (no fade-in from black) and **zero fade-out dimming** at the end, so Reels loop smoothly.
- **Brand Footer:** Subtle rounded Words app icon + `"Words — daily quotes & widget • link in bio"`.

---

### 3. Audio Engine & ACE-Step 1.5 Studio (`core/audio_engine.py`, `scripts/generate_acestep_vault.py`)
- **Cloud Audio Vault (`Words_Audio_Vault` in Google Drive):**
  - Stores all mastered `.aac` tracks (`ace_*` ACE-Step 1.5 tracks, `lib_*` curated tracks, `gen_*` pattern compositions).
- **Smart Selection & Zero Repetition:**
  - Prioritizes **`ace_*`** Suno-class tracks first.
  - Tracks the last `200` filenames and `30` song families in `data/audio_recent_tracks.txt` (synced by GitHub Actions) so songs never repeat back-to-back.
- **Studio Mastering:**
  - Broadcast loudness normalization (`loudnorm=I=-16:TP=-1.5:LRA=11`) prevents sudden volume jumps.
  - Smooth quarter-sine (`qsin`) `0.85s–0.90s` fade-in and fade-out for seamless audio looping.
- **Local ACE-Step 1.5 Generator (Apple Silicon M5):**
  - Installed at `~/ai-models/ACE-Step-1.5` using native `MLX-DiT` + `MLX-VAE` (`offload_to_cpu=True`, ~3.5–7.3 GB RAM).
  - Rotates across 8 genres, 6 moods, 12 keys, and random diffusion seeds (`seed=-1`), masters to `.aac`, and uploads directly to Google Drive.

---

### 4. Master Quotes Vault & Foundry (`core/master_library.py`, `scripts/craft_quotes_foundry.py`)
- **Single Source of Truth:** Google Drive Sheet `Words_Master_Quotes_Database` (`1Xi2YJXYMYS7o0VcGxKQyRhecwV5bnI15fvoUUeWr-sI`).
- **De-duplication:** Checks both `Used_On_IG` in the Google Sheet and normalized quote text in `data/marketing.db` so no quote is ever repeated.
- **Offline Fallback:** `fallback_content/curated_quotes.json` provides a built-in safety net if Drive is unreachable.

---

## Live Monitoring (How to Check If Everything Is Running)

1. **Google Drive Mobile App:** Open `Words_Marketing_Reels` → **`SYSTEM_STATUS.txt`** for a 10-line live card showing:
   - Live Meta API health (`🟢 HEALTHY` vs `🔴 ERROR` if a token ever expires)
   - Overdue post detection (`⚠️ DELAYED`)
   - Next Reel due time (IST), queue depth, quote vault count, and audio vault count.
2. **GitHub Actions Tab:** Check `Publish Due Instagram Reels` workflow runs.
3. **cron-job.org Dashboard:** Verify HTTP `204` status on scheduled pings.

---

## Accounts, IDs & Cloud Map

| Service | Account / Name | Identifier / URL |
| :--- | :--- | :--- |
| **Instagram** | `@wordsofficialapp` | Account ID: `17841466209941665` |
| **Facebook Page** | `WordsApp` | Page ID: `1484930338032468` (linked to IG for Stories) |
| **GitHub Repo** | `Himanshu-2030/words-marketing-automation` | `PUBLIC` (unlimited free Actions minutes) |
| **Cloud Scheduler** | `cron-job.org` | Pings `publish_reels.yml` every 3 hours (`workflow_dispatch`) |
| **Google Drive Videos** | `Words_Marketing_Reels` | Folder ID: `17VJu-eoMzDFex_wB8vOB3pLTvhB-rIA0` |
| **Google Drive Audio** | `Words_Audio_Vault` | Folder ID: `1kH1IKlOB62xCZaVI290gGDRKNuVww_hF` (pure `ace_*.aac` only) |
| **Google Drive Quotes** | `Words_Master_Quotes_Database` | Sheet ID: `1Xi2YJXYMYS7o0VcGxKQyRhecwV5bnI15fvoUUeWr-sI` |
| **Google Drive Status** | `SYSTEM_STATUS.txt` | Inside `Words_Marketing_Reels` (10-line live mobile card) |
| **Google OAuth App** | Client ID prefix `167708707432` | Keep Publishing Status = **In Production** (prevents 7-day expiry) |
| **Local AI Music Studio** | ACE-Step 1.5 (Apple M5 MLX) | `~/ai-models/ACE-Step-1.5` |

### When Do You Ever Need to Act?
- **Daily / Weekly:** **Never.** Everything runs 100% in the cloud with your laptop closed.
- **Only if `SYSTEM_STATUS.txt` turns `🔴 ERROR`:** Usually means a Meta token was revoked (only happens if you change your IG username/Accounts Center link) or Google OAuth expired.
- **Optional (every ~1–2 months):** Run `scripts/generate_acestep_vault.py --count 30` on your MacBook to add fresh ACE-Step 1.5 songs so your soundtrack keeps evolving.
- **Optional (once a year):** Run `scripts/seed_year_quotes.py` or `scripts/craft_quotes_foundry.py --sync` to add another year of clean original quotes.

---

## Key Maintenance & Token Checklist (1-Year Hands-Off)

| Credential / Service | Where It Lives | Expiry & Notes |
| :--- | :--- | :--- |
| **`INSTAGRAM_ACCESS_TOKEN`** | `.env` + GitHub Secrets | Long-lived token for `@wordsofficialapp` (`17841466209941665`). |
| **`FACEBOOK_ACCESS_TOKEN`** | `.env` + GitHub Secrets | Never-expiring Page token for `WordsApp` (`1484930338032468`). *(Note: changing IG username/Accounts Center links revokes old Meta tokens—re-auth via OAuth if you ever change handles.)* |
| **`GOOGLE_DRIVE_REFRESH_TOKEN`** | `.env` + GitHub Secrets | Permanent **only if** Google Cloud OAuth Consent Screen (`167708707432`) is set to **In Production** (Testing mode expires every 7 days). |
| **`GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON`** | `credentials/` + GitHub Secrets | Never expires. Used for reading/updating existing Drive files (`SYSTEM_STATUS.txt`, audio downloads). |

---

## Local CLI Commands (MacBook)

```bash
# Activate project environment
source venv/bin/activate

# 1. Check live diagnostics (FFmpeg, Meta APIs, Google Drive)
python scripts/verify_setup.py

# 2. Refresh live status card in repo & Google Drive
python core/system_monitor.py

# 3. Generate & upload N new Suno-class ACE-Step 1.5 tracks to Google Drive
/Users/himanshunirmalkar/ai-models/ACE-Step-1.5/.venv/bin/python scripts/generate_acestep_vault.py --count 30

# 4. Craft & sync original copyright-free quotes to Master Google Sheet
python scripts/craft_quotes_foundry.py --count 50 --category "Discipline & Focus" --sync

# 5. Manually publish due Reels right now
python scripts/publish_due.py
```
