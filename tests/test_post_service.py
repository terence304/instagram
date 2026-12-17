"""Tests for PostService."""

import sys
import os

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user import User
from services.post_service import PostService


@pytest_asyncio.fixture
async def sample_user(db_session, id_gen):
    user = User(
        user_id=id_gen.generate(),
        username="alice",
        email="alice@test.com",
        password_hash="hashed",
        display_name="Alice",
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.fixture
def post_service(id_gen):
    return PostService(id_gen)


@pytest.mark.asyncio
async def test_create_post(db_session, post_service, sample_user):
    post = await post_service.create_post(
        db_session,
        user_id=sample_user.user_id,
        media_url="/media/1/original.jpg",
        media_type=1,
        caption="Hello world",
    )
    assert post.post_id > 0
    assert post.user_id == sample_user.user_id
    assert post.caption == "Hello world"
    assert post.media_type == 1


@pytest.mark.asyncio
async def test_get_post(db_session, post_service, sample_user):
    post = await post_service.create_post(
        db_session, sample_user.user_id, "/media/1/img.jpg", 1
    )
    fetched = await post_service.get_post(db_session, post.post_id)
    assert fetched is not None
    assert fetched.post_id == post.post_id


@pytest.mark.asyncio
async def test_get_post_not_found(db_session, post_service):
    fetched = await post_service.get_post(db_session, 999999)
    assert fetched is None


@pytest.mark.asyncio
async def test_delete_post(db_session, post_service, sample_user):
    post = await post_service.create_post(
        db_session, sample_user.user_id, "/media/1/img.jpg", 1
    )
    deleted = await post_service.delete_post(db_session, post.post_id, sample_user.user_id)
    assert deleted is True
    fetched = await post_service.get_post(db_session, post.post_id)
    assert fetched is None


@pytest.mark.asyncio
async def test_delete_post_wrong_owner(db_session, post_service, sample_user, id_gen):
    post = await post_service.create_post(
        db_session, sample_user.user_id, "/media/1/img.jpg", 1
    )
    deleted = await post_service.delete_post(db_session, post.post_id, id_gen.generate())
    assert deleted is False


@pytest.mark.asyncio
async def test_get_user_posts_pagination(db_session, post_service, sample_user):
    posts = []
    for i in range(5):
        p = await post_service.create_post(
            db_session, sample_user.user_id, f"/media/{i}/img.jpg", 1, f"Post {i}"
        )
        posts.append(p)

    # Get first page
    page1 = await post_service.get_user_posts(db_session, sample_user.user_id, limit=3)
    assert len(page1) == 3
    assert page1[0].post_id > page1[1].post_id  # newest first

    # Get second page using cursor
    page2 = await post_service.get_user_posts(
        db_session, sample_user.user_id, cursor=page1[-1].post_id, limit=3
    )
    assert len(page2) == 2


@pytest.mark.asyncio
async def test_get_post_count(db_session, post_service, sample_user):
    for i in range(3):
        await post_service.create_post(
            db_session, sample_user.user_id, f"/media/{i}/img.jpg", 1
        )
    count = await post_service.get_post_count(db_session, sample_user.user_id)
    assert count == 3
