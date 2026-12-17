"""Instagram-like Social Media System -- FastAPI application entry point.

Wires together all services and routers.

Run:
    uvicorn main:app --reload --port 8000
"""

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI

from config import config
from models.database import init_db
from routers import auth, feed, follows, posts, users
from services.feed_service import FeedService
from services.follow_service import FollowService
from services.id_generator import SnowflakeIDGenerator
from services.media_service import MediaService
from services.post_service import PostService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@dataclass
class AppState:
    """Central holder for all service instances."""
    id_generator: SnowflakeIDGenerator
    post_service: PostService
    follow_service: FollowService
    feed_service: FeedService
    media_service: MediaService


# Global app state -- accessed by routers via `from main import app_state`
app_state: AppState = None  # type: ignore


@asynccontextmanager
async def lifespan(app: FastAPI):
    global app_state

    await init_db()
    logger.info("Database initialized")

    id_gen = SnowflakeIDGenerator(
        datacenter_id=config.datacenter_id,
        machine_id=config.machine_id,
    )

    app_state = AppState(
        id_generator=id_gen,
        post_service=PostService(id_gen),
        follow_service=FollowService(),
        feed_service=FeedService(),
        media_service=MediaService(),
    )

    logger.info(
        "Instagram server %s started (dc=%d, machine=%d)",
        config.server_id, config.datacenter_id, config.machine_id,
    )

    yield

    logger.info("Instagram server stopped")


app = FastAPI(
    title="Instagram System",
    description="Social media with posts, follows, and news feed",
    version="1.0.0",
    lifespan=lifespan,
)

# Register routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(posts.router)
app.include_router(follows.router)
app.include_router(feed.router)


@app.get("/health")
async def health():
    return {"status": "ok", "server_id": config.server_id}
