"""Media service -- handles file uploads and thumbnail generation.

In production this would use S3 pre-signed URLs and an async processing
pipeline. For local dev we store files on the local filesystem and do
synchronous thumbnail generation with Pillow.
"""

import logging
import os
import uuid
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)

ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_VIDEO_TYPES = {"video/mp4", "video/quicktime"}
THUMBNAIL_SIZE = (150, 150)


class MediaService:
    """Handles media upload and processing."""

    def __init__(self, storage_path: str | None = None, base_url: str | None = None):
        self.storage_path = Path(storage_path or config.media_storage_path)
        self.base_url = base_url or config.media_base_url
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def _media_dir(self, post_id: int) -> Path:
        d = self.storage_path / str(post_id)
        d.mkdir(parents=True, exist_ok=True)
        return d

    async def save_upload(
        self, file_data: bytes, content_type: str, post_id: int
    ) -> dict:
        """Save uploaded media file and generate thumbnail if photo.

        Returns dict with media_url, thumbnail_url, media_type.
        """
        if content_type in ALLOWED_PHOTO_TYPES:
            media_type = 1  # photo
            ext = _ext_for(content_type)
        elif content_type in ALLOWED_VIDEO_TYPES:
            media_type = 2  # video
            ext = ".mp4"
        else:
            raise ValueError(f"Unsupported content type: {content_type}")

        media_dir = self._media_dir(post_id)
        filename = f"original{ext}"
        filepath = media_dir / filename
        filepath.write_bytes(file_data)

        media_url = f"{self.base_url}/{post_id}/{filename}"
        thumbnail_url = None

        if media_type == 1:
            thumbnail_url = self._generate_thumbnail(file_data, media_dir, post_id)

        return {
            "media_url": media_url,
            "thumbnail_url": thumbnail_url,
            "media_type": media_type,
        }

    def _generate_thumbnail(
        self, file_data: bytes, media_dir: Path, post_id: int
    ) -> str | None:
        """Generate a thumbnail for a photo. Returns URL or None."""
        try:
            from io import BytesIO
            from PIL import Image

            img = Image.open(BytesIO(file_data))
            img.thumbnail(THUMBNAIL_SIZE)
            thumb_path = media_dir / "thumb.jpg"
            img.save(thumb_path, "JPEG")
            return f"{self.base_url}/{post_id}/thumb.jpg"
        except Exception:
            logger.exception("Failed to generate thumbnail for post %s", post_id)
            return None

    async def delete_media(self, post_id: int) -> None:
        """Delete all media files for a post."""
        import shutil
        media_dir = self.storage_path / str(post_id)
        if media_dir.exists():
            shutil.rmtree(media_dir)


def _ext_for(content_type: str) -> str:
    return {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }.get(content_type, ".jpg")
