"""Post service -- create, read, delete posts."""

import logging

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from models.post import Post
from services.id_generator import SnowflakeIDGenerator

logger = logging.getLogger(__name__)


class PostService:
    def __init__(self, id_gen: SnowflakeIDGenerator):
        self.id_gen = id_gen

    async def create_post(
        self,
        db: AsyncSession,
        user_id: int,
        media_url: str,
        media_type: int,
        caption: str | None = None,
        thumbnail_url: str | None = None,
    ) -> Post:
        """Create a new post and return it."""
        post = Post(
            post_id=self.id_gen.generate(),
            user_id=user_id,
            caption=caption,
            media_type=media_type,
            media_url=media_url,
            thumbnail_url=thumbnail_url,
        )
        db.add(post)
        await db.commit()
        logger.info("Created post %s by user %s", post.post_id, user_id)
        return post

    async def get_post(self, db: AsyncSession, post_id: int) -> Post | None:
        result = await db.execute(select(Post).where(Post.post_id == post_id))
        return result.scalar_one_or_none()

    async def delete_post(self, db: AsyncSession, post_id: int, user_id: int) -> bool:
        """Delete a post. Returns True if deleted, False if not found or not owner."""
        result = await db.execute(
            select(Post).where(Post.post_id == post_id, Post.user_id == user_id)
        )
        post = result.scalar_one_or_none()
        if not post:
            return False
        await db.delete(post)
        await db.commit()
        return True

    async def get_user_posts(
        self, db: AsyncSession, user_id: int, cursor: int | None = None, limit: int = 20
    ) -> list[Post]:
        """Get a user's posts in reverse chronological order (cursor-based)."""
        query = select(Post).where(Post.user_id == user_id)
        if cursor:
            query = query.where(Post.post_id < cursor)
        query = query.order_by(Post.post_id.desc()).limit(limit)
        result = await db.execute(query)
        return list(result.scalars().all())

    async def get_posts_by_ids(self, db: AsyncSession, post_ids: list[int]) -> list[Post]:
        """Fetch posts by a list of IDs, preserving order."""
        if not post_ids:
            return []
        result = await db.execute(select(Post).where(Post.post_id.in_(post_ids)))
        posts_map = {p.post_id: p for p in result.scalars().all()}
        return [posts_map[pid] for pid in post_ids if pid in posts_map]

    async def get_post_count(self, db: AsyncSession, user_id: int) -> int:
        result = await db.execute(
            select(func.count()).select_from(Post).where(Post.user_id == user_id)
        )
        return result.scalar() or 0
