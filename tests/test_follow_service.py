"""Tests for FollowService."""

import sys
import os

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user import User
from services.follow_service import FollowService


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


@pytest.fixture
def follow_service():
    return FollowService()


@pytest.mark.asyncio
async def test_follow(db_session, follow_service, users):
    alice, bob, _ = users
    result = await follow_service.follow(db_session, alice.user_id, bob.user_id)
    assert result is True


@pytest.mark.asyncio
async def test_follow_idempotent(db_session, follow_service, users):
    alice, bob, _ = users
    await follow_service.follow(db_session, alice.user_id, bob.user_id)
    result = await follow_service.follow(db_session, alice.user_id, bob.user_id)
    assert result is False  # already following


@pytest.mark.asyncio
async def test_cannot_follow_self(db_session, follow_service, users):
    alice, _, _ = users
    with pytest.raises(ValueError, match="Cannot follow yourself"):
        await follow_service.follow(db_session, alice.user_id, alice.user_id)


@pytest.mark.asyncio
async def test_cannot_follow_nonexistent(db_session, follow_service, users):
    alice, _, _ = users
    with pytest.raises(ValueError, match="User not found"):
        await follow_service.follow(db_session, alice.user_id, 999999)


@pytest.mark.asyncio
async def test_unfollow(db_session, follow_service, users):
    alice, bob, _ = users
    await follow_service.follow(db_session, alice.user_id, bob.user_id)
    result = await follow_service.unfollow(db_session, alice.user_id, bob.user_id)
    assert result is True


@pytest.mark.asyncio
async def test_unfollow_not_following(db_session, follow_service, users):
    alice, bob, _ = users
    result = await follow_service.unfollow(db_session, alice.user_id, bob.user_id)
    assert result is False


@pytest.mark.asyncio
async def test_get_followers(db_session, follow_service, users):
    alice, bob, charlie = users
    await follow_service.follow(db_session, bob.user_id, alice.user_id)
    await follow_service.follow(db_session, charlie.user_id, alice.user_id)

    followers = await follow_service.get_followers(db_session, alice.user_id)
    follower_ids = {u.user_id for u in followers}
    assert bob.user_id in follower_ids
    assert charlie.user_id in follower_ids


@pytest.mark.asyncio
async def test_get_following(db_session, follow_service, users):
    alice, bob, charlie = users
    await follow_service.follow(db_session, alice.user_id, bob.user_id)
    await follow_service.follow(db_session, alice.user_id, charlie.user_id)

    following = await follow_service.get_following(db_session, alice.user_id)
    following_ids = {u.user_id for u in following}
    assert bob.user_id in following_ids
    assert charlie.user_id in following_ids


@pytest.mark.asyncio
async def test_get_follower_count(db_session, follow_service, users):
    alice, bob, charlie = users
    await follow_service.follow(db_session, bob.user_id, alice.user_id)
    await follow_service.follow(db_session, charlie.user_id, alice.user_id)

    count = await follow_service.get_follower_count(db_session, alice.user_id)
    assert count == 2


@pytest.mark.asyncio
async def test_is_following(db_session, follow_service, users):
    alice, bob, _ = users
    assert await follow_service.is_following(db_session, alice.user_id, bob.user_id) is False
    await follow_service.follow(db_session, alice.user_id, bob.user_id)
    assert await follow_service.is_following(db_session, alice.user_id, bob.user_id) is True


@pytest.mark.asyncio
async def test_get_following_ids(db_session, follow_service, users):
    alice, bob, charlie = users
    await follow_service.follow(db_session, alice.user_id, bob.user_id)
    await follow_service.follow(db_session, alice.user_id, charlie.user_id)

    ids = await follow_service.get_following_ids(db_session, alice.user_id)
    assert set(ids) == {bob.user_id, charlie.user_id}
