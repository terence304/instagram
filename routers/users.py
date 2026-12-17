"""Users router -- profile operations."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import get_db
from routers.deps import get_current_user_id
from services import user_service

router = APIRouter(prefix="/v1/users", tags=["users"])


class ProfileResponse(BaseModel):
    user_id: str
    username: str
    display_name: str | None
    bio: str | None
    profile_pic_url: str | None
    follower_count: int
    following_count: int
    created_at: str | None


class UpdateProfileRequest(BaseModel):
    display_name: str | None = None
    bio: str | None = None
    profile_pic_url: str | None = None


class UserSummary(BaseModel):
    user_id: str
    username: str
    display_name: str | None
    profile_pic_url: str | None


@router.get("/{user_id}", response_model=ProfileResponse)
async def get_profile(user_id: int, db: AsyncSession = Depends(get_db)):
    profile = await user_service.get_profile(db, user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="User not found")
    return profile


@router.put("/me", response_model=ProfileResponse)
async def update_my_profile(
    req: UpdateProfileRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await user_service.update_profile(
        db, current_user_id, req.display_name, req.bio, req.profile_pic_url
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    profile = await user_service.get_profile(db, current_user_id)
    return profile


@router.get("/search/", response_model=list[UserSummary])
async def search_users(q: str, limit: int = 20, db: AsyncSession = Depends(get_db)):
    users = await user_service.search_users(db, q, min(limit, 100))
    return [
        UserSummary(
            user_id=str(u.user_id),
            username=u.username,
            display_name=u.display_name,
            profile_pic_url=u.profile_pic_url,
        )
        for u in users
    ]
