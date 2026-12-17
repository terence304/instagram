"""Follows router -- follow/unfollow users, list followers/following."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import get_db
from routers.deps import get_current_user_id

router = APIRouter(prefix="/v1/users", tags=["follows"])


class FollowResponse(BaseModel):
    status: str
    follower_id: str
    followee_id: str


class UserSummary(BaseModel):
    user_id: str
    username: str
    display_name: str | None
    profile_pic_url: str | None


@router.post("/{user_id}/follow", response_model=FollowResponse)
async def follow_user(
    user_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    try:
        newly_followed = await app_state.follow_service.follow(db, current_user_id, user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if newly_followed:
        # Backfill feed with followee's recent posts
        await app_state.feed_service.backfill_feed(db, current_user_id, user_id)

    return FollowResponse(
        status="followed" if newly_followed else "already_following",
        follower_id=str(current_user_id),
        followee_id=str(user_id),
    )


@router.delete("/{user_id}/follow", response_model=FollowResponse)
async def unfollow_user(
    user_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    unfollowed = await app_state.follow_service.unfollow(db, current_user_id, user_id)

    if unfollowed:
        # Remove unfollowed user's posts from feed cache
        await app_state.feed_service.remove_user_posts_from_feed(db, current_user_id, user_id)

    return FollowResponse(
        status="unfollowed" if unfollowed else "not_following",
        follower_id=str(current_user_id),
        followee_id=str(user_id),
    )


@router.get("/{user_id}/followers", response_model=list[UserSummary])
async def get_followers(
    user_id: int,
    cursor: int | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    users = await app_state.follow_service.get_followers(db, user_id, cursor, min(limit, 100))
    return [
        UserSummary(
            user_id=str(u.user_id),
            username=u.username,
            display_name=u.display_name,
            profile_pic_url=u.profile_pic_url,
        )
        for u in users
    ]


@router.get("/{user_id}/following", response_model=list[UserSummary])
async def get_following(
    user_id: int,
    cursor: int | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    from main import app_state

    users = await app_state.follow_service.get_following(db, user_id, cursor, min(limit, 100))
    return [
        UserSummary(
            user_id=str(u.user_id),
            username=u.username,
            display_name=u.display_name,
            profile_pic_url=u.profile_pic_url,
        )
        for u in users
    ]
