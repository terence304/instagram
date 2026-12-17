"""Tests for FeedService -- hybrid fan-out."""

import sys
import os

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user import User
from models.post import Post
from models.follow import Follow
from services.feed_service import FeedService
from services.post_service import PostService


@pytest_asyncio.fixture
async def users(db_session, id_gen):
    alice = User(
        user_id=id_gen.generate(), username="alice", email="alice@test.com",
        password_hash="h", display_name="Alice",
    )
    bob = User(
        user_id=id_gen.generate(), username="bob", email="bob@test.com",
        password_hash="h", display_name="Bob",
    )
    charlie = User(
        user_id=id_gen.generate(), username="charlie", email="charlie@test.com",
        password_hash="h", display_name="Charlie",
    )
    db_session.add_all([alice, bob, charlie])
    await db_session.commit()
    return alice, bob, charlie


@pytest_asyncio.fixture
async def follow_alice_bob(db_session, users):
    """Alice follows Bob."""
    alice, bob, _ = users
    follow = Follow(follower_id=alice.user_id, followee_id=bob.user_id)
    db_session.add(follow)
    await db_session.commit()
    return alice, bob


@pytest.fixture
def feed_service():
    return FeedService(celebrity_threshold=10_000)


@pytest.fixture
def post_service(id_gen):
    return PostService(id_gen)


# ---- Fan-out on write tests ----

@pytest.mark.asyncio
async def test_fan_out_post(db_session, feed_service, post_service, follow_alice_bob):
    alice, bob = follow_alice_bob

    post = await post_service.create_post(
        db_session, bob.user_id, "/media/1/img.jpg", 1, "Bob's post"
    )
    updated = await feed_service.fan_out_post(db_session, bob.user_id, post.post_id)
    assert updated == 2  # alice + bob (author)

    # Alice's feed should contain Bob's post
    assert feed_service.get_cache_size(alice.user_id) == 1
    feed = await feed_service.get_feed(db_session, alice.user_id)
    assert len(feed) == 1
    assert feed[0].post_id == post.post_id


@pytest.mark.asyncio
async def test_fan_out_skips_celebrities(db_session, id_gen):
    """Celebrity (>= threshold followers) should not fan-out on write."""
    service = FeedService(celebrity_threshold=2)

    celeb = User(
        user_id=id_gen.generate(), username="celeb", email="celeb@test.com",
        password_hash="h", display_name="Celebrity",
    )
    f1 = User(
        user_id=id_gen.generate(), username="fan1", email="fan1@test.com",
        password_hash="h", display_name="Fan1",
    )
    f2 = User(
        user_id=id_gen.generate(), username="fan2", email="fan2@test.com",
        password_hash="h", display_name="Fan2",
    )
    db_session.add_all([celeb, f1, f2])
    await db_session.commit()

    # 2 followers = meets celebrity threshold
    db_session.add(Follow(follower_id=f1.user_id, followee_id=celeb.user_id))
    db_session.add(Follow(follower_id=f2.user_id, followee_id=celeb.user_id))
    await db_session.commit()

    post = Post(
        post_id=id_gen.generate(), user_id=celeb.user_id,
        media_url="/img.jpg", media_type=1,
    )
    db_session.add(post)
    await db_session.commit()

    updated = await service.fan_out_post(db_session, celeb.user_id, post.post_id)
    assert updated == 0  # fan-out skipped

    # Fans' feeds should be empty (no fan-out)
    assert service.get_cache_size(f1.user_id) == 0


@pytest.mark.asyncio
async def test_celebrity_posts_fetched_on_read(db_session, id_gen):
    """Celebrity posts should appear via fan-out on read."""
    service = FeedService(celebrity_threshold=2)

    celeb = User(
        user_id=id_gen.generate(), username="celeb2", email="celeb2@test.com",
        password_hash="h", display_name="Celebrity2",
    )
    fan = User(
        user_id=id_gen.generate(), username="fan3", email="fan3@test.com",
        password_hash="h", display_name="Fan3",
    )
    other_fan = User(
        user_id=id_gen.generate(), username="fan4", email="fan4@test.com",
        password_hash="h", display_name="Fan4",
    )
    db_session.add_all([celeb, fan, other_fan])
    await db_session.commit()

    # 2 followers -> celebrity
    db_session.add(Follow(follower_id=fan.user_id, followee_id=celeb.user_id))
    db_session.add(Follow(follower_id=other_fan.user_id, followee_id=celeb.user_id))
    await db_session.commit()

    # Celebrity creates a post (not fanned out)
    post = Post(
        post_id=id_gen.generate(), user_id=celeb.user_id,
        media_url="/celeb.jpg", media_type=1,
    )
    db_session.add(post)
    await db_session.commit()

    # Fan reads feed -> should get celebrity's post via fan-out on read
    feed = await service.get_feed(db_session, fan.user_id)
    assert len(feed) == 1
    assert feed[0].post_id == post.post_id


# ---- Backfill tests ----

@pytest.mark.asyncio
async def test_backfill_feed(db_session, feed_service, post_service, users):
    alice, bob, _ = users

    # Bob creates 3 posts before Alice follows
    for i in range(3):
        await post_service.create_post(
            db_session, bob.user_id, f"/media/{i}/img.jpg", 1, f"Post {i}"
        )

    # Alice follows Bob -> backfill
    await feed_service.backfill_feed(db_session, alice.user_id, bob.user_id)

    assert feed_service.get_cache_size(alice.user_id) == 3


@pytest.mark.asyncio
async def test_remove_user_posts_from_feed(db_session, feed_service, post_service, follow_alice_bob):
    alice, bob = follow_alice_bob

    post = await post_service.create_post(
        db_session, bob.user_id, "/img.jpg", 1
    )
    await feed_service.fan_out_post(db_session, bob.user_id, post.post_id)
    assert feed_service.get_cache_size(alice.user_id) == 1

    # Alice unfollows Bob
    await feed_service.remove_user_posts_from_feed(db_session, alice.user_id, bob.user_id)
    assert feed_service.get_cache_size(alice.user_id) == 0


# ---- Pagination tests ----

@pytest.mark.asyncio
async def test_feed_pagination(db_session, feed_service, post_service, follow_alice_bob):
    alice, bob = follow_alice_bob

    posts = []
    for i in range(5):
        p = await post_service.create_post(
            db_session, bob.user_id, f"/media/{i}/img.jpg", 1, f"Post {i}"
        )
        await feed_service.fan_out_post(db_session, bob.user_id, p.post_id)
        posts.append(p)

    # First page
    page1 = await feed_service.get_feed(db_session, alice.user_id, limit=3)
    assert len(page1) == 3
    assert page1[0].post_id > page1[1].post_id  # newest first

    # Second page
    page2 = await feed_service.get_feed(
        db_session, alice.user_id, cursor=page1[-1].post_id, limit=3
    )
    assert len(page2) == 2


# ---- Multiple sources in feed ----

@pytest.mark.asyncio
async def test_feed_merges_multiple_followees(db_session, feed_service, post_service, users):
    alice, bob, charlie = users

    # Alice follows both Bob and Charlie
    db_session.add(Follow(follower_id=alice.user_id, followee_id=bob.user_id))
    db_session.add(Follow(follower_id=alice.user_id, followee_id=charlie.user_id))
    await db_session.commit()

    # Both post
    p1 = await post_service.create_post(db_session, bob.user_id, "/b.jpg", 1, "Bob's")
    await feed_service.fan_out_post(db_session, bob.user_id, p1.post_id)

    p2 = await post_service.create_post(db_session, charlie.user_id, "/c.jpg", 1, "Charlie's")
    await feed_service.fan_out_post(db_session, charlie.user_id, p2.post_id)

    feed = await feed_service.get_feed(db_session, alice.user_id)
    assert len(feed) == 2
    # Newest first
    assert feed[0].post_id == p2.post_id
    assert feed[1].post_id == p1.post_id


@pytest.mark.asyncio
async def test_feed_cache_trim(db_session, id_gen):
    """Feed cache should trim to max size."""
    service = FeedService(celebrity_threshold=10_000, cache_size=3)

    user_id = id_gen.generate()
    for _ in range(5):
        service._push_to_feed(user_id, id_gen.generate())

    assert service.get_cache_size(user_id) == 3
