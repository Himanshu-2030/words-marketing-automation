-- SQLite schema for Automated Instagram Marketing Engine

CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY,
    text TEXT UNIQUE NOT NULL,
    author TEXT DEFAULT 'Anonymous',
    category TEXT DEFAULT 'Mental toughness',
    source TEXT DEFAULT 'gemini',
    times_used INTEGER DEFAULT 0,
    last_used_at TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS posts (
    id TEXT PRIMARY KEY,
    quote_id TEXT,
    hook TEXT,
    quote_text TEXT NOT NULL,
    caption TEXT NOT NULL,
    hashtags TEXT,
    cta TEXT,
    video_filename TEXT,
    video_local_path TEXT,
    storage_url TEXT,
    status TEXT DEFAULT 'draft',
    scheduled_for TEXT,
    published_at TEXT,
    ig_container_id TEXT,
    ig_media_id TEXT,
    fb_post_id TEXT,
    fb_status TEXT DEFAULT 'pending',
    retry_count INTEGER DEFAULT 0,
    last_error TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(quote_id) REFERENCES quotes(id)
);

CREATE TABLE IF NOT EXISTS analytics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id TEXT,
    ig_media_id TEXT NOT NULL,
    views INTEGER DEFAULT 0,
    reach INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saved INTEGER DEFAULT 0,
    engagement_rate REAL DEFAULT 0.0,
    synced_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(post_id) REFERENCES posts(id)
);

CREATE TABLE IF NOT EXISTS system_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    level TEXT NOT NULL,
    module TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
CREATE INDEX IF NOT EXISTS idx_posts_scheduled_for ON posts(scheduled_for);
CREATE INDEX IF NOT EXISTS idx_quotes_times_used ON quotes(times_used);
