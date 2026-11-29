"""Shared constants and project paths for the scraper."""

from __future__ import annotations

import logging
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
RETRIEVED_DIR = BASE_DIR / "retrieved"
IMAGE_DIR = RETRIEVED_DIR / "images"
METADATA_DIR = RETRIEVED_DIR / "metadata"
CSV_MANIFEST = METADATA_DIR / "image_manifest.csv"
JSON_MANIFEST = METADATA_DIR / "image_manifest.json"

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
SOURCE_NAME = "Wikimedia Commons"
CONTACT_ENV_VAR = "FISHFINDER_CONTACT"

DEFAULT_POOL_SIZE = 8  # candidates kept per species (per query plan, see plan_queries)
VARIANT_POOL_FRACTION = 5 / 8  # per-variant pool for adult/juvenile and male/female
MIN_LONG_SIDE = 1200  # pixels; print-oriented minimum
MIN_SHORT_SIDE = 700
MAX_IMAGE_SIZE_MB = 30
THUMBNAIL_WIDTH = 2560  # used only when the original exceeds MAX_IMAGE_SIZE_MB
SEARCH_PAGE_SIZE = 50
CATEGORY_SEARCH_PAGES = 3
TEXT_SEARCH_PAGES = 2
DEFAULT_DELAY_SECONDS = 1.5
REQUEST_TIMEOUT_SECONDS = 45
MAXLAG_SECONDS = 5
MAXLAG_RETRIES = 5

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp"}
MIME_EXTENSION = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
PIL_FORMAT_MIME = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}

CSV_FIELDS = [
    "scientific_name",
    "common_name",
    "search_query",
    "variant",
    "variant_basis",
    "photo_slot",
    "identification_basis",
    "file_name",
    "local_path",
    "pageid",
    "source_id",
    "observation_id",
    "commons_title",
    "source_name",
    "source_page",
    "original_image_url",
    "download_kind",
    "photographer",
    "credit",
    "licence",
    "licence_family",
    "licence_url",
    "attribution_required",
    "description",
    "width",
    "height",
    "mime",
    "file_size",
    "sha256",
    "score",
    "flags",
    "downloaded_at",
    "review_status",
]

LOGGER = logging.getLogger("fishfinder.scraper")
