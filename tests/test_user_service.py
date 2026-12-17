"""Tests for user_service."""

import sys
import os

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user import User
from models.follow import Follow
from services import user_service


@pytest_asyncio.fixture
async def alice(db_session, id_gen):
    user = User(
        user_id=id_gen.generate(), username="alice", email="alice@test.com",
        password_hash="h", display_name="Alice", bio="Hello",
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.mark.asyncio
async def test_get_profile(db_session, alice):
    profile = await user_service.get_profile(db_session, alice.user_id)
    assert profile is not None
    assert profile["username"] == "alice"
    assert profile["display_name"] == "Alice"
    assert profile["follower_count"] == 0
    assert profile["following_count"] == 0


@pytest.mark.asyncio
async def test_get_profile_not_found(db_session):
    profile = await user_service.get_profile(db_session, 999999)
    assert profile is None


@pytest.mark.asyncio
async def test_update_profile(db_session, alice):
    updated = await user_service.update_profile(
        db_session, alice.user_id, display_name="Alice W", bio="Updated bio"
    )
    assert updated is not None
    profile = await user_service.get_profile(db_session, alice.user_id)
    assert profile["display_name"] == "Alice W"
    assert profile["bio"] == "Updated bio"


@pytest.mark.asyncio
async def test_search_users(db_session, alice, id_gen):
    bob = User(
        user_id=id_gen.generate(), username="bob", email="bob@test.com",
        password_hash="h", display_name="Bob",
    )
    db_session.add(bob)
    await db_session.commit()

    results = await user_service.search_users(db_session, "ali")
    assert len(results) == 1
    assert results[0].username == "alice"

    results = await user_service.search_users(db_session, "b")
    assert len(results) == 1
    assert results[0].username == "bob"


@pytest.mark.asyncio
async def test_profile_includes_follower_counts(db_session, alice, id_gen):
    bob = User(
        user_id=id_gen.generate(), username="bob2", email="bob2@test.com",
        password_hash="h", display_name="Bob2",
    )
    db_session.add(bob)
    await db_session.commit()

    db_session.add(Follow(follower_id=bob.user_id, followee_id=alice.user_id))
    await db_session.commit()

    profile = await user_service.get_profile(db_session, alice.user_id)
    assert profile["follower_count"] == 1
    assert profile["following_count"] == 0
