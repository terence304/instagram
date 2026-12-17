"""Tests for MediaService."""

import sys
import os
import shutil
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.media_service import MediaService


@pytest.fixture
def media_dir():
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def media_service(media_dir):
    return MediaService(storage_path=media_dir, base_url="/media")


@pytest.mark.asyncio
async def test_save_photo(media_service, media_dir):
    # Create a minimal valid JPEG (smallest valid JPEG is a few hundred bytes)
    # Use a simple 1x1 pixel red JPEG
    from PIL import Image
    from io import BytesIO
    img = Image.new("RGB", (100, 100), color="red")
    buf = BytesIO()
    img.save(buf, format="JPEG")
    file_data = buf.getvalue()

    result = await media_service.save_upload(file_data, "image/jpeg", 12345)

    assert result["media_type"] == 1
    assert "/12345/original.jpg" in result["media_url"]
    assert result["thumbnail_url"] is not None
    assert "/12345/thumb.jpg" in result["thumbnail_url"]

    # Files should exist on disk
    assert os.path.exists(os.path.join(media_dir, "12345", "original.jpg"))
    assert os.path.exists(os.path.join(media_dir, "12345", "thumb.jpg"))


@pytest.mark.asyncio
async def test_save_video(media_service, media_dir):
    file_data = b"\x00" * 1024  # fake video data
    result = await media_service.save_upload(file_data, "video/mp4", 67890)

    assert result["media_type"] == 2
    assert "/67890/original.mp4" in result["media_url"]
    assert result["thumbnail_url"] is None  # no thumbnail for video in dev


@pytest.mark.asyncio
async def test_unsupported_content_type(media_service):
    with pytest.raises(ValueError, match="Unsupported content type"):
        await media_service.save_upload(b"data", "application/pdf", 1)


@pytest.mark.asyncio
async def test_delete_media(media_service, media_dir):
    from PIL import Image
    from io import BytesIO
    img = Image.new("RGB", (10, 10), color="blue")
    buf = BytesIO()
    img.save(buf, format="JPEG")

    await media_service.save_upload(buf.getvalue(), "image/jpeg", 11111)
    assert os.path.exists(os.path.join(media_dir, "11111"))

    await media_service.delete_media(11111)
    assert not os.path.exists(os.path.join(media_dir, "11111"))


@pytest.mark.asyncio
async def test_save_png(media_service, media_dir):
    from PIL import Image
    from io import BytesIO
    img = Image.new("RGBA", (50, 50), color="green")
    buf = BytesIO()
    img.save(buf, format="PNG")

    result = await media_service.save_upload(buf.getvalue(), "image/png", 22222)
    assert result["media_type"] == 1
    assert "/22222/original.png" in result["media_url"]
