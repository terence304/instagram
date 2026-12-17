"""Tests for auth_service."""

import sys
import os

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.auth_service import (
    authenticate_user,
    create_access_token,
    decode_token,
    hash_password,
    register_user,
    verify_password,
)
from services.id_generator import SnowflakeIDGenerator


@pytest.fixture
def id_gen():
    return SnowflakeIDGenerator()


def test_hash_and_verify_password():
    hashed = hash_password("secret123")
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_create_and_decode_token():
    token = create_access_token(123456)
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == "123456"


def test_decode_invalid_token():
    assert decode_token("invalid.token.here") is None


@pytest.mark.asyncio
async def test_register_user(db_session, id_gen):
    user = await register_user(db_session, id_gen, "testuser", "test@test.com", "pass123")
    assert user.username == "testuser"
    assert user.email == "test@test.com"
    assert user.user_id > 0


@pytest.mark.asyncio
async def test_authenticate_user(db_session, id_gen):
    await register_user(db_session, id_gen, "auth_user", "auth@test.com", "mypassword")
    user = await authenticate_user(db_session, "auth_user", "mypassword")
    assert user is not None
    assert user.username == "auth_user"


@pytest.mark.asyncio
async def test_authenticate_wrong_password(db_session, id_gen):
    await register_user(db_session, id_gen, "auth_user2", "auth2@test.com", "correct")
    user = await authenticate_user(db_session, "auth_user2", "wrong")
    assert user is None


@pytest.mark.asyncio
async def test_authenticate_nonexistent_user(db_session):
    user = await authenticate_user(db_session, "nobody", "pass")
    assert user is None
