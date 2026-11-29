"""iNaturalist observation-photo source for the Fishfinder candidate pipeline.

This adapter uses the public iNaturalist v1 API conservatively: one request per
second, a small per-species result page, a descriptive User-Agent, and only
photos whose *photo-level* licence permits non-commercial reuse.
All downloaded files remain pending human review.
"""
from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

LOGGER = logging.getLogger("fishfinder.scraper.inaturalist")
API_ROOT = "https://api.inaturalist.org/v1"
# Includes CC0, attribution, attribution-sharealike, and their non-commercial
# counterparts. Excludes ND, all-rights-reserved, and unknown licences.
ALLOWED_PHOTO_LICENSES = (
    "cc0,cc-by,cc-by-sa,cc-by-nc,cc-by-nc-sa"
)
PER_PAGE = 60
MAX_PAGES = 2
REQUEST_DELAY_SECONDS = 1.1
TIMEOUT = 45


def _get_json(session: requests.Session, url: str, params: dict[str, Any]) -> dict[str, Any]:
    response = session.get(url, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Unexpected iNaturalist API response")
    return payload


def _safe(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", "_", value.strip()).strip(" ._")
    return value[:100] or "unnamed"


def _licence_label(code: str) -> tuple[str, str]:
    labels = {
        "cc0": ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/"),
        "cc-by": ("CC BY", "https://creativecommons.org/licenses/by/4.0/"),
        "cc-by-sa": ("CC BY-SA", "https://creativecommons.org/licenses/by-sa/4.0/"),
        "cc-by-nc": ("CC BY-NC", "https://creativecommons.org/licenses/by-nc/4.0/"),
        "cc-by-nc-sa": ("CC BY-NC-SA", "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
    }
    return labels.get(code or "", (code or "Unknown", ""))


def _original_url(photo_url: str) -> str:
    # iNaturalist photo URLs are size variants ending in e.g. /square.jpg.
    # Ask for the original rendition where the URL follows that convention.
    return re.sub(r"/(square|small|medium|large)\.(jpg|jpeg|png)$", r"/original.\2", photo_url, flags=re.IGNORECASE)


def _download(session: requests.Session, url: str, destination: Path, max_mb: int) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(destination.suffix + ".part")
    limit = max_mb * 1024 * 1024
    try:
        with session.get(url, stream=True, timeout=TIMEOUT) as response:
            response.raise_for_status()
            ctype = response.headers.get("Content-Type", "").lower()
            if not ctype.startswith("image/"):
                LOGGER.warning("Not an image response: %s", url)
                return False
            length = response.headers.get("Content-Length")
            if length and int(length) > limit:
                LOGGER.warning("Image exceeds %d MB: %s", max_mb, url)
                return False
            size = 0
            with temp.open("wb") as out:
                for chunk in response.iter_content(64 * 1024):
                    if not chunk:
                        continue
                    size += len(chunk)
                    if size > limit:
                        LOGGER.warning("Image exceeded size cap: %s", url)
                        return False
                    out.write(chunk)
        if size == 0:
            return False
        temp.replace(destination)
        return True
    finally:
        if temp.exists():
            temp.unlink()


def collect_species(
    *,
    session: requests.Session,
    scientific_name: str,
    common_name: str,
    queries: list[str],
    image_root: Path,
    base_dir: Path,
    existing_records: dict[str, dict[str, str]],
    max_images_per_query: int = 3,
    min_width: int = 1000,
    max_image_size_mb: int = 30,
) -> int:
    """Find and download licensed iNaturalist photos for one species."""
    taxon_payload = _get_json(
        session, f"{API_ROOT}/taxa", {"q": scientific_name, "per_page": 10}
    )
    taxa = taxon_payload.get("results", [])
    taxon = next(
        (t for t in taxa if (t.get("name") or "").casefold() == scientific_name.casefold()),
        None,
    )
    if not taxon:
        LOGGER.warning("iNaturalist taxon not found: %s", scientific_name)
        return 0

    taxon_id = taxon["id"]
    time.sleep(REQUEST_DELAY_SECONDS)  # keep API calls near one request/second
    saved = 0
    seen_photo_ids: set[int] = set()
    species_dir = image_root / _safe(scientific_name)

    for query in queries:
        query_saved = 0
        variant = next((v for v in ("juvenile", "adult", "female", "male") if re.search(rf"\b{v}\b", query, re.IGNORECASE)), "")
        # Variant words are a ranking/search hint only, not a biological assertion.
        for page_no in range(1, MAX_PAGES + 1):
            params = {
                "taxon_id": taxon_id,
                "photos": "true",
                "photo_license": ALLOWED_PHOTO_LICENSES,
                "quality_grade": "research",
                "per_page": PER_PAGE,
                "page": page_no,
                "order_by": "created_at",
                "order": "desc",
                "fields": "id,uri,photos,taxon,name,description,observed_on,quality_grade",
            }
            payload = _get_json(session, f"{API_ROOT}/observations", params)
            observations = payload.get("results", [])
            if not observations:
                break

            for observation in observations:
                obs_url = observation.get("uri") or f"https://www.inaturalist.org/observations/{observation.get('id')}"
                evidence_text = " ".join([observation.get("description") or "", *(p.get("attribution") or "" for p in observation.get("photos", []))]).casefold()
                variant_terms = {
                    "juvenile": ("juvenile", "juvenile", "juvénile", "giovanile", "young"),
                    "adult": ("adult", "adulte", "adulto"),
                    "female": ("female", "femelle", "femmina"),
                    "male": ("male", "mâle", "maschio"),
                }
                if variant and not any(term in evidence_text for term in variant_terms[variant]):
                    continue
                for photo in observation.get("photos", []):
                    photo_id = photo.get("id")
                    if not photo_id or photo_id in seen_photo_ids:
                        continue
                    seen_photo_ids.add(photo_id)
                    licence_code = (photo.get("license_code") or "").lower()
                    if licence_code not in ALLOWED_PHOTO_LICENSES.split(","):
                        continue
                    photo_url = photo.get("url") or ""
                    if not photo_url:
                        continue
                    original_url = _original_url(photo_url)
                    ext = Path(urlparse(original_url).path).suffix.lower()
                    if ext not in {".jpg", ".jpeg", ".png"}:
                        ext = ".jpg"
                    attribution = photo.get("attribution") or ""
                    filename = _safe(f"inat_{photo_id}_{variant or 'species'}") + ext
                    destination = species_dir / filename
                    try:
                        relative = str(destination.relative_to(base_dir))
                    except ValueError:
                        relative = str(destination)
                    if relative in existing_records or destination.exists():
                        continue

                    # The observation API does not guarantee image dimensions.
                    # Download the original rendition, then retain it for visual review.
                    if not _download(session, original_url, destination, max_image_size_mb):
                        continue
                    licence_name, licence_url = _licence_label(licence_code)
                    photographer = attribution
                    description = observation.get("description") or ""
                    record = {
                        "scientific_name": scientific_name,
                        "common_name": common_name,
                        "search_query": f"{query} [iNaturalist]" + (f" [{variant}]" if variant else ""),
                        "file_name": destination.name,
                        "local_path": relative,
                        "commons_title": "",
                        "source_name": "iNaturalist",
                        "source_page": obs_url,
                        "original_image_url": original_url,
                        "photographer": photographer,
                        "credit": attribution,
                        "licence": licence_name,
                        "licence_url": licence_url,
                        "description": description,
                        "width": "",
                        "height": "",
                        "mime": "image/jpeg" if ext in {".jpg", ".jpeg"} else "image/png",
                        "review_status": "pending",
                        "source_id": str(photo_id),
                        "observation_id": str(observation.get("id", "")),
                    }
                    existing_records[relative] = record
                    saved += 1
                    query_saved += 1
                    LOGGER.info("Saved iNaturalist photo %s (%s)", photo_id, licence_name)
                    time.sleep(REQUEST_DELAY_SECONDS)
                    if query_saved >= max_images_per_query:
                        break
                if query_saved >= max_images_per_query:
                    break
            time.sleep(REQUEST_DELAY_SECONDS)
            if query_saved >= max_images_per_query:
                break
    return saved
