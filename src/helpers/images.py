"""Image download, validation, hashing and file naming."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import requests
from PIL import Image

from .config import (
    MAX_IMAGE_SIZE_MB,
    MIME_EXTENSION,
    MIN_LONG_SIDE,
    MIN_SHORT_SIDE,
    PIL_FORMAT_MIME,
    REQUEST_TIMEOUT_SECONDS,
)
from .text import safe_filename


@dataclass(frozen=True)
class ImageInfo:
    sha256: str
    file_size: int
    width: int
    height: int
    mime: str


class ImageValidationError(Exception):
    """The downloaded bytes are not an acceptable image."""



def validate_image_file(path: Path, expected_mime: str) -> tuple[int, int, str]:
    """Decode the file with Pillow and return (width, height, mime)."""
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image_format = image.format or ""
            width, height = image.size
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ImageValidationError(f"not a decodable image: {error}") from error

    mime = PIL_FORMAT_MIME.get(image_format)
    if mime is None:
        raise ImageValidationError(f"unsupported image format {image_format!r}")
    if mime != expected_mime:
        raise ImageValidationError(f"content is {mime} but Commons reports {expected_mime}")
    if max(width, height) < MIN_LONG_SIDE or min(width, height) < MIN_SHORT_SIDE:
        raise ImageValidationError(f"image too small after download: {width}x{height}")
    return width, height, mime


def hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def download_to_part(
    session: requests.Session, url: str, part_path: Path, expected_mime: str
) -> ImageInfo:
    """Stream ``url`` into ``part_path`` and validate it. Caller moves it into place."""
    max_bytes = MAX_IMAGE_SIZE_MB * 1024 * 1024
    with session.get(url, stream=True, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if not content_type.startswith("image/"):
            raise ImageValidationError(f"non-image response ({content_type or 'no type'})")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > max_bytes:
            raise ImageValidationError("declared size exceeds limit")

        total = 0
        with part_path.open("wb") as output:
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise ImageValidationError("download exceeded size limit")
                output.write(chunk)

    if total == 0:
        raise ImageValidationError("empty response")
    width, height, mime = validate_image_file(part_path, expected_mime)
    sha256, size = hash_file(part_path)
    return ImageInfo(sha256=sha256, file_size=size, width=width, height=height, mime=mime)


def image_filename(
    scientific_name: str, variant: str, pageid: int | str, mime: str, tag: str = ""
) -> str:
    """Deterministic, short, filesystem-safe name; the source id guarantees uniqueness.

    ``tag`` marks non-Commons sources (e.g. ``inat``) so ids from different sources never clash.
    """
    species_part = safe_filename(scientific_name.lower().replace(" ", "_"), 40)
    variant_part = safe_filename(variant, 12) if variant else "any"
    key = f"{safe_filename(tag, 10)}-{pageid}" if tag else f"{pageid}"
    return f"{species_part}_{variant_part}_{key}{MIME_EXTENSION[mime]}"
