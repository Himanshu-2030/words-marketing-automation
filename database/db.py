import sqlite3
import re
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from config.settings import DB_PATH, BASE_DIR

SCHEMA_PATH = BASE_DIR / "database/schema.sql"


def get_connection() -> sqlite3.Connection:
    """Returns a connection to the SQLite database with row factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initializes the SQLite database with the schema and runs minor migrations."""
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema = f.read()
    with get_connection() as conn:
        conn.executescript(schema)
        # Migrate columns for Facebook integration if missing
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(posts)")
        existing_cols = [r["name"] for r in cursor.fetchall()]
        if "fb_post_id" not in existing_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN fb_post_id TEXT")
        if "fb_status" not in existing_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN fb_status TEXT DEFAULT 'pending'")


def log_event(level: str, module: str, message: str) -> None:
    """Logs an internal system event to the database."""
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO system_logs (level, module, message) VALUES (?, ?, ?)",
                (level.upper(), module, message)
            )
    except Exception as e:
        print(f"[LOG FAIL] {level} {module}: {message} (Error: {e})")


def get_all_quote_texts() -> List[str]:
    """Retrieves all existing quote texts for duplicate detection."""
    with get_connection() as conn:
        rows = conn.execute("SELECT text FROM quotes").fetchall()
        return [row["text"] for row in rows]


def save_quote(quote_id: str, text: str, author: str, category: str, source: str) -> bool:
    """Inserts a quote into the database. Returns True if inserted, False if already exists."""
    with get_connection() as conn:
        try:
            conn.execute(
                """
                INSERT INTO quotes (id, text, author, category, source, times_used, created_at)
                VALUES (?, ?, ?, ?, ?, 0, datetime('now'))
                """,
                (quote_id, text, author, category, source)
            )
            return True
        except sqlite3.IntegrityError:
            return False


def mark_quote_used(quote_id: str) -> None:
    """Increments the usage count and updates last_used_at timestamp for a quote."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE quotes
            SET times_used = times_used + 1, last_used_at = datetime('now')
            WHERE id = ?
            """,
            (quote_id,)
        )


def create_post(
    post_id: str,
    quote_id: Optional[str],
    hook: str,
    quote_text: str,
    caption: str,
    hashtags: str,
    cta: str,
    video_filename: str,
    video_local_path: str,
    status: str = "draft",
    scheduled_for: Optional[str] = None
) -> None:
    """Creates a new post entry in the database."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO posts (
                id, quote_id, hook, quote_text, caption, hashtags, cta,
                video_filename, video_local_path, status, scheduled_for, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (
                post_id, quote_id, hook, quote_text, caption, hashtags, cta,
                video_filename, video_local_path, status, scheduled_for
            )
        )


def update_post(post_id: str, **kwargs) -> None:
    """Updates fields of a post dynamically."""
    if not kwargs:
        return
    set_clause = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [post_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE posts SET {set_clause} WHERE id = ?", values)


def get_post(post_id: str) -> Optional[Dict[str, Any]]:
    """Gets a post by its ID."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        return dict(row) if row else None


def get_due_posts(limit: int = 1) -> List[Dict[str, Any]]:
    """Returns posts that are scheduled and ready to be published (scheduled_for <= now)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM posts
            WHERE status = 'scheduled'
              AND (scheduled_for IS NULL OR scheduled_for <= datetime('now'))
            ORDER BY scheduled_for ASC
            LIMIT ?
            """,
            (limit,)
        )
        return [dict(r) for r in rows]


def claim_due_posts(limit: int = 1) -> List[Dict[str, Any]]:
    """
    Atomically claims due scheduled posts for publishing by switching them to `publishing`.
    This prevents duplicate claims when multiple workers run on the same database file.
    """
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            """
            SELECT * FROM posts
            WHERE status = 'scheduled'
              AND (scheduled_for IS NULL OR scheduled_for <= datetime('now'))
            ORDER BY scheduled_for ASC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

        if not rows:
            return []

        post_ids = [row["id"] for row in rows]
        placeholders = ",".join("?" for _ in post_ids)
        conn.execute(
            f"UPDATE posts SET status = 'publishing' WHERE status = 'scheduled' AND id IN ({placeholders})",
            post_ids
        )

        return [dict(r) for r in rows]


def get_scheduled_queue_count() -> int:
    """Returns how many posts are waiting in the scheduled queue."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) as count FROM posts WHERE status = 'scheduled'"
        ).fetchone()
        return row["count"] if row else 0


def get_posts_by_status(status: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Returns posts with a specific status."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM posts WHERE status = ? ORDER BY created_at DESC LIMIT ?",
            (status, limit)
        ).fetchall()
        return [dict(r) for r in rows]


def _normalize_quote_text(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_quote_text_already_published(quote_text: str) -> bool:
    """Checks whether an equivalent quote text already exists among published posts."""
    normalized_target = _normalize_quote_text(quote_text)
    if not normalized_target:
        return False

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT quote_text FROM posts WHERE status = 'published'"
        ).fetchall()

    for row in rows:
        if _normalize_quote_text(row["quote_text"]) == normalized_target:
            return True
    return False


def record_analytics(
    post_id: str,
    ig_media_id: str,
    views: int,
    reach: int,
    likes: int,
    comments: int,
    shares: int,
    saved: int
) -> None:
    """Records Instagram performance metrics for a published reel."""
    engagement = (likes + comments + shares + saved)
    rate = (engagement / reach * 100) if reach > 0 else 0.0
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO analytics (
                post_id, ig_media_id, views, reach, likes, comments, shares, saved, engagement_rate, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (post_id, ig_media_id, views, reach, likes, comments, shares, saved, round(rate, 2))
        )
