"""User profile service."""

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from models.follow import Follow
from models.user import User


async def get_profile(db: AsyncSession, user_id: int) -> dict | None:
    """Get user profile with follower/following counts."""
    result = await db.execute(select(User).where(User.user_id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return None

    follower_count = await _count(db, Follow.followee_id, user_id)
    following_count = await _count(db, Follow.follower_id, user_id)

    return {
        "user_id": str(user.user_id),
        "username": user.username,
        "display_name": user.display_name,
        "bio": user.bio,
        "profile_pic_url": user.profile_pic_url,
        "follower_count": follower_count,
        "following_count": following_count,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


async def update_profile(
    db: AsyncSession,
    user_id: int,
    display_name: str | None = None,
    bio: str | None = None,
    profile_pic_url: str | None = None,
) -> User | None:
    """Update user profile fields."""
    result = await db.execute(select(User).where(User.user_id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return None

    if display_name is not None:
        user.display_name = display_name
    if bio is not None:
        user.bio = bio
    if profile_pic_url is not None:
        user.profile_pic_url = profile_pic_url

    await db.commit()
    return user


async def search_users(db: AsyncSession, query: str, limit: int = 20) -> list[User]:
    """Search users by username prefix."""
    result = await db.execute(
        select(User)
        .where(User.username.ilike(f"{query}%"))
        .limit(limit)
    )
    return list(result.scalars().all())


async def _count(db: AsyncSession, column, value: int) -> int:
    result = await db.execute(select(func.count()).where(column == value))
    return result.scalar() or 0
