"""Feed router -- get user's news feed."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from config import config
from models.database import get_db
from routers.deps import get_current_user_id

router = APIRouter(prefix="/v1/feed", tags=["feed"])


class FeedPostResponse(BaseModel):
    post_id: str
    user_id: str
    caption: str | None
    media_type: int
    media_url: str
    thumbnail_url: str | None
    created_at: str | None


class FeedResponse(BaseModel):
    posts: list[FeedPostResponse]
    next_cursor: str | None


@router.get("/", response_model=FeedResponse)
async def get_feed(
    cursor: int | None = Query(default=None, description="Post ID cursor for pagination"),
    limit: int = Query(default=20, le=100, description="Number of posts per page"),
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    posts = await app_state.feed_service.get_feed(
        db, current_user_id, cursor=cursor, limit=limit
    )

    feed_posts = [
        FeedPostResponse(
            post_id=str(p.post_id),
            user_id=str(p.user_id),
            caption=p.caption,
            media_type=p.media_type,
            media_url=p.media_url,
            thumbnail_url=p.thumbnail_url,
            created_at=p.created_at.isoformat() if p.created_at else None,
        )
        for p in posts
    ]

    next_cursor = str(posts[-1].post_id) if posts else None
    return FeedResponse(posts=feed_posts, next_cursor=next_cursor)
