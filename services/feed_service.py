"""Feed service -- hybrid fan-out feed generation.

Normal users (< celebrity_threshold followers): fan-out on write.
  - When they post, push post_id into each follower's feed cache.
Celebrities (>= celebrity_threshold followers): fan-out on read.
  - Their posts are fetched and merged at feed-read time.

Feed cache is an in-memory sorted dict (simulates Redis sorted set).
In production, this would be Redis ZREVRANGEBYSCORE.
"""

import logging
from collections import defaultdict
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import config
from models.follow import Follow
from models.post import Post

logger = logging.getLogger(__name__)


class FeedService:
    """Hybrid fan-out feed service with in-memory cache (dev) or Redis (prod)."""

    def __init__(self, celebrity_threshold: int | None = None, cache_size: int | None = None):
        self.celebrity_threshold = celebrity_threshold or config.celebrity_follower_threshold
        self.cache_size = cache_size or config.feed_cache_size
        # In-memory feed cache: user_id -> sorted list of (post_id,) newest first
        # In production: Redis sorted set with score = post_id (Snowflake, time-sortable)
        self._feed_cache: dict[int, list[int]] = defaultdict(list)

    # ---- Write path: fan-out on write ----

    async def fan_out_post(
        self, db: AsyncSession, author_id: int, post_id: int
    ) -> int:
        """Push post_id into followers' feed caches (fan-out on write).

        Skips fan-out if author is a celebrity (>= threshold followers).
        Returns the number of feeds updated.
        """
        follower_count = await self._get_follower_count(db, author_id)
        if follower_count >= self.celebrity_threshold:
            logger.info(
                "Skipping fan-out for celebrity %s (%d followers)",
                author_id, follower_count,
            )
            return 0

        follower_ids = await self._get_follower_ids(db, author_id)
        for fid in follower_ids:
            self._push_to_feed(fid, post_id)

        # Also push to author's own feed
        self._push_to_feed(author_id, post_id)
        return len(follower_ids) + 1

    async def remove_post_from_feeds(
        self, db: AsyncSession, author_id: int, post_id: int
    ) -> None:
        """Remove a deleted post from all follower feed caches."""
        follower_ids = await self._get_follower_ids(db, author_id)
        for fid in follower_ids:
            self._remove_from_feed(fid, post_id)
        self._remove_from_feed(author_id, post_id)

    async def backfill_feed(
        self, db: AsyncSession, follower_id: int, followee_id: int, count: int = 20
    ) -> None:
        """Backfill follower's feed with followee's recent posts (on follow)."""
        result = await db.execute(
            select(Post.post_id)
            .where(Post.user_id == followee_id)
            .order_by(Post.post_id.desc())
            .limit(count)
        )
        post_ids = list(result.scalars().all())
        for pid in post_ids:
            self._push_to_feed(follower_id, pid)

    async def remove_user_posts_from_feed(
        self, db: AsyncSession, follower_id: int, unfollowed_id: int
    ) -> None:
        """Remove unfollowed user's posts from feed (on unfollow)."""
        result = await db.execute(
            select(Post.post_id).where(Post.user_id == unfollowed_id)
        )
        post_ids = list(result.scalars().all())
        for pid in post_ids:
            self._remove_from_feed(follower_id, pid)

    # ---- Read path: hybrid merge ----

    async def get_feed(
        self,
        db: AsyncSession,
        user_id: int,
        cursor: int | None = None,
        limit: int = 20,
    ) -> list[Post]:
        """Get user's feed: merge cached feed + celebrity posts.

        1. Read pre-computed feed from cache (normal users' posts).
        2. Fetch recent posts from celebrities the user follows.
        3. Merge-sort by post_id (descending = newest first).
        4. Apply cursor + limit pagination.
        """
        # Step 1: cached post IDs (from fan-out on write)
        cached_ids = self._get_feed_ids(user_id)

        # Step 2: celebrity posts (fan-out on read)
        celebrity_ids = await self._get_celebrity_following(db, user_id)
        celebrity_post_ids: list[int] = []
        for celeb_id in celebrity_ids:
            result = await db.execute(
                select(Post.post_id)
                .where(Post.user_id == celeb_id)
                .order_by(Post.post_id.desc())
                .limit(limit)
            )
            celebrity_post_ids.extend(result.scalars().all())

        # Step 3: merge and deduplicate
        all_ids = sorted(set(cached_ids) | set(celebrity_post_ids), reverse=True)

        # Step 4: cursor pagination
        if cursor:
            all_ids = [pid for pid in all_ids if pid < cursor]
        page_ids = all_ids[:limit]

        if not page_ids:
            return []

        # Fetch full post objects
        result = await db.execute(select(Post).where(Post.post_id.in_(page_ids)))
        posts_map = {p.post_id: p for p in result.scalars().all()}
        return [posts_map[pid] for pid in page_ids if pid in posts_map]

    # ---- Cache operations (in-memory, would be Redis in prod) ----

    def _push_to_feed(self, user_id: int, post_id: int) -> None:
        """Add post_id to user's feed cache, maintaining sorted order and max size."""
        feed = self._feed_cache[user_id]
        if post_id not in feed:
            # Insert in sorted position (descending)
            feed.append(post_id)
            feed.sort(reverse=True)
            # Trim to max cache size
            if len(feed) > self.cache_size:
                feed[:] = feed[: self.cache_size]

    def _remove_from_feed(self, user_id: int, post_id: int) -> None:
        feed = self._feed_cache.get(user_id)
        if feed and post_id in feed:
            feed.remove(post_id)

    def _get_feed_ids(self, user_id: int) -> list[int]:
        return list(self._feed_cache.get(user_id, []))

    def get_cache_size(self, user_id: int) -> int:
        return len(self._feed_cache.get(user_id, []))

    # ---- DB helpers ----

    async def _get_follower_ids(self, db: AsyncSession, user_id: int) -> list[int]:
        result = await db.execute(
            select(Follow.follower_id).where(Follow.followee_id == user_id)
        )
        return list(result.scalars().all())

    async def _get_follower_count(self, db: AsyncSession, user_id: int) -> int:
        from sqlalchemy import func
        result = await db.execute(
            select(func.count()).where(Follow.followee_id == user_id)
        )
        return result.scalar() or 0

    async def _get_celebrity_following(self, db: AsyncSession, user_id: int) -> list[int]:
        """Get IDs of celebrities that user follows (follower_count >= threshold)."""
        from sqlalchemy import func

        # Subquery: followee IDs with their follower counts
        following_ids = await db.execute(
            select(Follow.followee_id).where(Follow.follower_id == user_id)
        )
        followee_ids = list(following_ids.scalars().all())
        if not followee_ids:
            return []

        # For each followee, check if they're a celebrity
        celebrities = []
        for fid in followee_ids:
            count_result = await db.execute(
                select(func.count()).where(Follow.followee_id == fid)
            )
            count = count_result.scalar() or 0
            if count >= self.celebrity_threshold:
                celebrities.append(fid)

        return celebrities
