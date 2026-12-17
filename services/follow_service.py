"""Follow service -- manage follow/unfollow relationships."""

import logging

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from models.follow import Follow
from models.user import User

logger = logging.getLogger(__name__)


class FollowService:

    async def follow(self, db: AsyncSession, follower_id: int, followee_id: int) -> bool:
        """Follow a user. Returns True if newly followed, False if already following."""
        if follower_id == followee_id:
            raise ValueError("Cannot follow yourself")

        # Check followee exists
        result = await db.execute(select(User.user_id).where(User.user_id == followee_id))
        if not result.scalar_one_or_none():
            raise ValueError("User not found")

        # Check if already following
        existing = await db.execute(
            select(Follow).where(
                Follow.follower_id == follower_id,
                Follow.followee_id == followee_id,
            )
        )
        if existing.scalar_one_or_none():
            return False

        follow = Follow(follower_id=follower_id, followee_id=followee_id)
        db.add(follow)
        await db.commit()
        logger.info("User %s followed %s", follower_id, followee_id)
        return True

    async def unfollow(self, db: AsyncSession, follower_id: int, followee_id: int) -> bool:
        """Unfollow a user. Returns True if unfollowed, False if was not following."""
        result = await db.execute(
            select(Follow).where(
                Follow.follower_id == follower_id,
                Follow.followee_id == followee_id,
            )
        )
        follow = result.scalar_one_or_none()
        if not follow:
            return False
        await db.delete(follow)
        await db.commit()
        logger.info("User %s unfollowed %s", follower_id, followee_id)
        return True

    async def get_followers(
        self, db: AsyncSession, user_id: int, cursor: int | None = None, limit: int = 20
    ) -> list[User]:
        """Get users who follow the given user."""
        query = (
            select(User)
            .join(Follow, Follow.follower_id == User.user_id)
            .where(Follow.followee_id == user_id)
        )
        if cursor:
            query = query.where(User.user_id < cursor)
        query = query.order_by(User.user_id.desc()).limit(limit)
        result = await db.execute(query)
        return list(result.scalars().all())

    async def get_following(
        self, db: AsyncSession, user_id: int, cursor: int | None = None, limit: int = 20
    ) -> list[User]:
        """Get users that the given user follows."""
        query = (
            select(User)
            .join(Follow, Follow.followee_id == User.user_id)
            .where(Follow.follower_id == user_id)
        )
        if cursor:
            query = query.where(User.user_id < cursor)
        query = query.order_by(User.user_id.desc()).limit(limit)
        result = await db.execute(query)
        return list(result.scalars().all())

    async def get_following_ids(self, db: AsyncSession, user_id: int) -> list[int]:
        """Get all user IDs that the given user follows."""
        result = await db.execute(
            select(Follow.followee_id).where(Follow.follower_id == user_id)
        )
        return list(result.scalars().all())

    async def get_follower_ids(self, db: AsyncSession, user_id: int) -> list[int]:
        """Get all user IDs that follow the given user."""
        result = await db.execute(
            select(Follow.follower_id).where(Follow.followee_id == user_id)
        )
        return list(result.scalars().all())

    async def get_follower_count(self, db: AsyncSession, user_id: int) -> int:
        result = await db.execute(
            select(func.count()).where(Follow.followee_id == user_id)
        )
        return result.scalar() or 0

    async def is_following(self, db: AsyncSession, follower_id: int, followee_id: int) -> bool:
        result = await db.execute(
            select(Follow).where(
                Follow.follower_id == follower_id,
                Follow.followee_id == followee_id,
            )
        )
        return result.scalar_one_or_none() is not None
