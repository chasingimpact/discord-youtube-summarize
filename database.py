import sqlite3
from datetime import datetime
from typing import Optional
from dataclasses import dataclass

from config import DATABASE_PATH


@dataclass
class CachedVideo:
    url: str
    video_id: str
    title: str
    description: str
    duration_seconds: int
    transcript: str
    summary: str
    key_points: str
    segment_start: int
    segment_end: int
    processed_at: str


def init_db():
    """Initialize the database and create tables if they don't exist."""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    # Check if we need to migrate (add segment columns)
    cursor.execute("PRAGMA table_info(videos)")
    columns = [col[1] for col in cursor.fetchall()]

    if 'segment_start' not in columns:
        # Drop and recreate with new schema
        cursor.execute("DROP TABLE IF EXISTS videos")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            url TEXT PRIMARY KEY,
            video_id TEXT,
            title TEXT,
            description TEXT,
            duration_seconds INTEGER,
            transcript TEXT,
            summary TEXT,
            key_points TEXT,
            segment_start INTEGER DEFAULT 0,
            segment_end INTEGER DEFAULT 0,
            processed_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def get_cached_video(url: str) -> Optional[CachedVideo]:
    """Retrieve a cached video by URL (includes segment in key)."""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM videos WHERE url = ?", (url,))
    row = cursor.fetchone()
    conn.close()

    if row:
        return CachedVideo(
            url=row[0],
            video_id=row[1],
            title=row[2],
            description=row[3],
            duration_seconds=row[4],
            transcript=row[5],
            summary=row[6],
            key_points=row[7],
            segment_start=row[8],
            segment_end=row[9],
            processed_at=row[10],
        )
    return None


def save_video(
    url: str,
    video_id: str,
    title: str,
    description: str,
    duration_seconds: int,
    transcript: str,
    summary: str,
    key_points: str,
    segment_start: int = 0,
    segment_end: int = 0,
):
    """Save a processed video to the cache."""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT OR REPLACE INTO videos
        (url, video_id, title, description, duration_seconds, transcript, summary, key_points, segment_start, segment_end, processed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            url,
            video_id,
            title,
            description,
            duration_seconds,
            transcript,
            summary,
            key_points,
            segment_start,
            segment_end,
            datetime.utcnow().isoformat(),
        ),
    )
    conn.commit()
    conn.close()


def is_processed(url: str) -> bool:
    """Check if a video URL has already been processed."""
    return get_cached_video(url) is not None


# Initialize database on module import
init_db()
