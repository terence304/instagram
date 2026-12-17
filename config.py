"""Application configuration."""

import os
from dataclasses import dataclass


@dataclass
class Config:
    # Server
    server_id: str = os.getenv("SERVER_ID", "instagram-server-1")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))

    # Database (SQLite for local dev, swap to PostgreSQL in prod)
    database_url: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./instagram.db")

    # Redis (empty = use in-memory fallback)
    redis_url: str = os.getenv("REDIS_URL", "")

    # Snowflake ID
    datacenter_id: int = int(os.getenv("DATACENTER_ID", "0"))
    machine_id: int = int(os.getenv("MACHINE_ID", "0"))

    # Auth
    secret_key: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
    token_expire_minutes: int = int(os.getenv("TOKEN_EXPIRE_MINUTES", "1440"))

    # Feed
    feed_cache_size: int = 500  # max post_ids per user feed in Redis
    celebrity_follower_threshold: int = 10_000  # fan-out on read above this

    # Media (local filesystem for dev, S3 in prod)
    media_storage_path: str = os.getenv("MEDIA_STORAGE_PATH", "./media")
    media_base_url: str = os.getenv("MEDIA_BASE_URL", "/media")
    max_upload_size_mb: int = 50

    # Pagination
    default_page_size: int = 20
    max_page_size: int = 100


config = Config()
