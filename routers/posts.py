"""Posts router -- create, read, delete posts."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from config import config
from models.database import get_db
from routers.deps import get_current_user_id

router = APIRouter(prefix="/v1/posts", tags=["posts"])


class PostResponse(BaseModel):
    post_id: str
    user_id: str
    caption: str | None
    media_type: int
    media_url: str
    thumbnail_url: str | None
    created_at: str | None


def _post_to_response(post) -> PostResponse:
    return PostResponse(
        post_id=str(post.post_id),
        user_id=str(post.user_id),
        caption=post.caption,
        media_type=post.media_type,
        media_url=post.media_url,
        thumbnail_url=post.thumbnail_url,
        created_at=post.created_at.isoformat() if post.created_at else None,
    )


@router.post("/", response_model=PostResponse, status_code=201)
async def create_post(
    file: UploadFile = File(...),
    caption: str = Form(default=""),
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    file_data = await file.read()
    if len(file_data) > config.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large")

    # Save media
    post_id_temp = app_state.id_generator.generate()
    media_result = await app_state.media_service.save_upload(
        file_data, file.content_type or "image/jpeg", post_id_temp
    )

    # Create post record
    post = await app_state.post_service.create_post(
        db,
        user_id=current_user_id,
        media_url=media_result["media_url"],
        media_type=media_result["media_type"],
        caption=caption or None,
        thumbnail_url=media_result.get("thumbnail_url"),
    )

    # Fan-out to followers' feeds (async in production, inline here)
    await app_state.feed_service.fan_out_post(db, current_user_id, post.post_id)

    return _post_to_response(post)


@router.get("/{post_id}", response_model=PostResponse)
async def get_post(post_id: int, db: AsyncSession = Depends(get_db)):
    from main import app_state

    post = await app_state.post_service.get_post(db, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return _post_to_response(post)


@router.delete("/{post_id}", status_code=204)
async def delete_post(
    post_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    deleted = await app_state.post_service.delete_post(db, post_id, current_user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Post not found or not owner")

    # Remove from feed caches
    await app_state.feed_service.remove_post_from_feeds(db, current_user_id, post_id)
    # Delete media files
    await app_state.media_service.delete_media(post_id)


@router.get("/user/{user_id}", response_model=list[PostResponse])
async def get_user_posts(
    user_id: int,
    cursor: int | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    limit = min(limit, config.max_page_size)
    posts = await app_state.post_service.get_user_posts(db, user_id, cursor, limit)
    return [_post_to_response(p) for p in posts]
