"""
Collect candidate Mediterranean fish photographs from Wikimedia Commons.

Project layout (all paths are relative to this script):
    fishfinder/
        scrape_fish_photos.py
        pyproject.toml
        retrieved/
            images/
                <scientific_name>/
            metadata/
                image_manifest.csv
                image_manifest.json

Install:
    python -m pip install -e .

Run:
    python scrape_fish_photos.py

Important:
- This script collects candidates; it does not scientifically verify them.
- Review every image and its individual licence before printing or distributing.
- Replace CONTACT_EMAIL below with a real contact address.
- Wikimedia Commons metadata can be incomplete or inconsistent.
"""

from __future__ import annotations

import csv
import html
import json
import logging
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
RETRIEVED_DIR = BASE_DIR / "retrieved"
IMAGE_DIR = RETRIEVED_DIR / "images"
METADATA_DIR = RETRIEVED_DIR / "metadata"

CSV_MANIFEST = METADATA_DIR / "image_manifest.csv"
JSON_MANIFEST = METADATA_DIR / "image_manifest.json"

COMMONS_API = "https://commons.wikimedia.org/w/api.php"

CONTACT_EMAIL = "replace-with-your-email@example.com"
USER_AGENT = (
    "FishfinderMediterraneanCards/0.1 "
    f"(educational photo research; contact: {CONTACT_EMAIL})"
)

CANDIDATES_PER_QUERY = 3
MIN_IMAGE_WIDTH = 1000
MAX_IMAGE_SIZE_MB = 30
REQUEST_DELAY_SECONDS = 1.5
REQUEST_TIMEOUT_SECONDS = 45

# Only Creative Commons Attribution / Attribution-ShareAlike, CC0 and
# Public Domain candidates are retained by default. This is a preliminary
# metadata filter, not a legal determination.
ALLOWED_LICENSE_PATTERNS = (
    re.compile(r"^cc0(?:\s|$)", re.IGNORECASE),
    re.compile(r"^cc by(?:-sa)?\s*[1-4](?:\.0)?$", re.IGNORECASE),
    re.compile(r"^public domain$", re.IGNORECASE),
)

# scientific name, English search label, Wikimedia search phrases
SPECIES: list[tuple[str, str, list[str]]] = [
    ("Sparus aurata", "gilthead seabream", ["Sparus aurata"]),
    ("Oblada melanura", "saddled seabream", ["Oblada melanura"]),
    ("Dicentrarchus labrax", "European seabass", ["Dicentrarchus labrax"]),
    ("Chromis chromis", "damselfish", [
        "Chromis chromis adult",
        "Chromis chromis juvenile",
    ]),
    ("Coris julis", "Mediterranean rainbow wrasse", [
        "Coris julis male",
        "Coris julis female",
    ]),
    ("Diplodus sargus", "white seabream", ["Diplodus sargus"]),
    ("Diplodus vulgaris", "two-banded seabream", ["Diplodus vulgaris"]),
    ("Diplodus annularis", "annular seabream", ["Diplodus annularis"]),
    ("Diplodus puntazzo", "sharpsnout seabream", ["Diplodus puntazzo"]),
    ("Sarpa salpa", "salema", ["Sarpa salpa"]),
    ("Boops boops", "bogue", ["Boops boops"]),
    ("Mullus surmuletus", "striped red mullet", ["Mullus surmuletus"]),
    ("Serranus cabrilla", "comber", ["Serranus cabrilla"]),
    ("Serranus scriba", "painted comber", ["Serranus scriba"]),
    ("Thalassoma pavo", "ornate wrasse", ["Thalassoma pavo"]),
    ("Symphodus tinca", "peacock wrasse", ["Symphodus tinca"]),
    ("Symphodus mediterraneus", "axillary wrasse", ["Symphodus mediterraneus"]),
    ("Chelon labrosus", "thicklip grey mullet", ["Chelon labrosus"]),
    ("Atherina boyeri", "big-scale sand smelt", ["Atherina boyeri"]),
    ("Gobius auratus", "golden goby", ["Gobius auratus"]),
    ("Tripterygion tripteronotum", "red-black triplefin", [
        "Tripterygion tripteronotum",
    ]),
    ("Muraena helena", "Mediterranean moray", ["Muraena helena"]),
    ("Scorpaena porcus", "black scorpionfish", ["Scorpaena porcus"]),
    ("Epinephelus marginatus", "dusky grouper", ["Epinephelus marginatus"]),
    ("Dentex dentex", "common dentex", ["Dentex dentex"]),
    ("Zeus faber", "John Dory", ["Zeus faber"]),
    ("Pagellus erythrinus", "common pandora", ["Pagellus erythrinus"]),
    ("Mullus barbatus", "red mullet", ["Mullus barbatus"]),
    ("Mugil cephalus", "flathead grey mullet", ["Mugil cephalus"]),
    ("Labrus merula", "brown wrasse", ["Labrus merula"]),
]

CSV_FIELDS = [
    "scientific_name",
    "common_name",
    "source_name",
    "source_id",
    "observation_id",
    "search_query",
    "file_name",
    "local_path",
    "commons_title",
    "source_page",
    "original_image_url",
    "photographer",
    "credit",
    "licence",
    "licence_url",
    "description",
    "width",
    "height",
    "mime",
    "review_status",
]


# ---------------------------------------------------------------------------
# Logging and HTTP session
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
LOGGER = logging.getLogger("fishfinder.scraper")


def build_session() -> requests.Session:
    """Create an HTTP session with conservative retries."""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


SESSION = build_session()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def safe_filename(value: str, max_length: int = 100) -> str:
    """Return a Windows-safe filename component."""
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", "_", value.strip())
    value = value.strip(" ._")
    return (value or "unnamed")[:max_length]


def clean_metadata(value: Any) -> str:
    """Remove basic HTML markup and decode entities in Commons metadata."""
    if value is None:
        return ""
    text = re.sub(r"<br\s*/?>", " ", str(value), flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def metadata_value(metadata: dict[str, Any], key: str) -> str:
    item = metadata.get(key, {})
    if isinstance(item, dict):
        return clean_metadata(item.get("value", ""))
    return clean_metadata(item)


def license_is_candidate(license_name: str) -> bool:
    """Apply a conservative preliminary licence-name filter."""
    name = clean_metadata(license_name).strip()
    return any(pattern.fullmatch(name) for pattern in ALLOWED_LICENSE_PATTERNS)


def infer_variant(search_query: str) -> str:
    query = search_query.lower()
    for variant in ("juvenile", "adult", "female", "male"):
        if re.search(rf"\b{variant}\b", query):
            return variant
    return ""


def load_existing_manifest() -> dict[str, dict[str, str]]:
    """Load prior rows so reruns preserve the existing catalogue."""
    if not CSV_MANIFEST.exists():
        return {}

    with CSV_MANIFEST.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return {
            row["local_path"]: row
            for row in reader
            if row.get("local_path")
        }


def write_manifests(records: dict[str, dict[str, str]]) -> None:
    """Write the full catalogue as CSV and JSON."""
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = list(records.values())
    rows.sort(key=lambda row: (
        row.get("scientific_name", ""),
        row.get("search_query", ""),
        row.get("file_name", ""),
    ))

    with CSV_MANIFEST.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    with JSON_MANIFEST.open("w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Wikimedia Commons API
# ---------------------------------------------------------------------------

def search_commons(search_term: str) -> list[dict[str, Any]]:
    """Search Wikimedia Commons and return file pages with image metadata."""
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f'filetype:bitmap "{search_term}"',
        "gsrnamespace": 6,
        "gsrlimit": 30,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiextmetadatalanguage": "en",
    }

    response = SESSION.get(
        COMMONS_API,
        params=params,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()

    if "error" in payload:
        raise RuntimeError(f"Commons API error: {payload['error']}")

    pages = payload.get("query", {}).get("pages", {})
    return list(pages.values())


def make_record(
    scientific_name: str,
    common_name: str,
    search_query: str,
    page: dict[str, Any],
    image_info: dict[str, Any],
    metadata: dict[str, Any],
    destination: Path,
) -> dict[str, str]:
    title = page.get("title", "")
    licence = metadata_value(metadata, "LicenseShortName")
    page_url = (
        "https://commons.wikimedia.org/wiki/"
        + quote(title.replace(" ", "_"), safe=":_()")
    )

    try:
        relative_path = destination.relative_to(BASE_DIR)
    except ValueError:
        relative_path = destination

    return {
        "scientific_name": scientific_name,
        "common_name": common_name,
        "source_name": "Wikimedia Commons",
        "source_id": "",
        "observation_id": "",
        "search_query": search_query,
        "file_name": destination.name,
        "local_path": str(relative_path),
        "commons_title": title,
        "source_page": page_url,
        "original_image_url": image_info.get("url", ""),
        "photographer": metadata_value(metadata, "Artist"),
        "credit": metadata_value(metadata, "Credit"),
        "licence": licence,
        "licence_url": metadata_value(metadata, "LicenseUrl"),
        "description": metadata_value(metadata, "ImageDescription"),
        "width": str(image_info.get("width", "")),
        "height": str(image_info.get("height", "")),
        "mime": image_info.get("mime", ""),
        "review_status": "pending",
    }


# ---------------------------------------------------------------------------
# Download and validation
# ---------------------------------------------------------------------------

def download_image(image_url: str, destination: Path) -> bool:
    """Download an image after checking response type and maximum size."""
    max_bytes = MAX_IMAGE_SIZE_MB * 1024 * 1024
    temporary_path = destination.with_suffix(destination.suffix + ".part")

    try:
        with SESSION.get(
            image_url,
            stream=True,
            timeout=REQUEST_TIMEOUT_SECONDS,
        ) as response:
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()

            if not content_type.startswith("image/"):
                LOGGER.warning("Skipping non-image response: %s", image_url)
                return False

            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > max_bytes:
                LOGGER.warning("Skipping oversized image: %s", image_url)
                return False

            total = 0
            with temporary_path.open("wb") as output:
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        LOGGER.warning("Download exceeded size limit: %s", image_url)
                        return False
                    output.write(chunk)

        if total == 0:
            LOGGER.warning("Empty image response: %s", image_url)
            return False

        temporary_path.replace(destination)
        return True

    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def candidate_images(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter and sort candidates by pixel area, largest first."""
    candidates = []

    for page in pages:
        image_info_list = page.get("imageinfo", [])
        if not image_info_list:
            continue

        info = image_info_list[0]
        metadata = info.get("extmetadata", {})
        width = int(info.get("width") or 0)
        height = int(info.get("height") or 0)
        mime = info.get("mime", "")
        licence = metadata_value(metadata, "LicenseShortName")

        if width < MIN_IMAGE_WIDTH:
            continue
        if mime not in {"image/jpeg", "image/png", "image/webp"}:
            continue
        if not license_is_candidate(licence):
            continue
        if not info.get("url"):
            continue

        candidates.append({
            "page": page,
            "info": info,
            "metadata": metadata,
            "width": width,
            "height": height,
        })

    candidates.sort(
        key=lambda item: item["width"] * item["height"],
        reverse=True,
    )
    return candidates


# ---------------------------------------------------------------------------
# Main collection process
# ---------------------------------------------------------------------------

def collect_species(
    scientific_name: str,
    common_name: str,
    queries: list[str],
    records: dict[str, dict[str, str]],
) -> int:
    downloaded_count = 0
    species_dir = IMAGE_DIR / safe_filename(scientific_name)
    species_dir.mkdir(parents=True, exist_ok=True)

    for search_query in queries:
        LOGGER.info("Searching %s — query: %s", scientific_name, search_query)

        try:
            pages = search_commons(search_query)
            candidates = candidate_images(pages)
        except (requests.RequestException, ValueError, RuntimeError) as error:
            LOGGER.error("Search failed for %s: %s", search_query, error)
            time.sleep(REQUEST_DELAY_SECONDS)
            continue

        if not candidates:
            LOGGER.warning("No candidates passed the filters for %s", search_query)
            time.sleep(REQUEST_DELAY_SECONDS)
            continue

        saved_for_query = 0

        for candidate in candidates:
            if saved_for_query >= CANDIDATES_PER_QUERY:
                break

            page = candidate["page"]
            info = candidate["info"]
            metadata = candidate["metadata"]
            title = page.get("title", "unknown-file")
            image_url = info["url"]

            original_name = title.removeprefix("File:")
            original_stem = Path(original_name).stem
            extension = Path(urlparse(image_url).path).suffix.lower()

            if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
                extension = {
                    "image/jpeg": ".jpg",
                    "image/png": ".png",
                    "image/webp": ".webp",
                }.get(info.get("mime"), ".img")

            variant = infer_variant(search_query)
            prefix = safe_filename(search_query)
            stem = safe_filename(original_stem)
            filename = f"{prefix}_{stem}{extension}"
            destination = species_dir / filename

            # Avoid silently replacing a file already collected.
            if destination.exists():
                LOGGER.info("Already downloaded; retaining: %s", destination.name)
                saved_for_query += 1
                continue

            LOGGER.info(
                "Downloading %s (%sx%s, %s)",
                title,
                candidate["width"],
                candidate["height"],
                metadata_value(metadata, "LicenseShortName"),
            )

            try:
                success = download_image(image_url, destination)
            except requests.RequestException as error:
                LOGGER.error("Download failed for %s: %s", title, error)
                success = False

            if not success:
                continue

            record = make_record(
                scientific_name,
                common_name,
                search_query,
                page,
                info,
                metadata,
                destination,
            )
            if variant:
                record["search_query"] = f"{search_query} [{variant}]"

            records[record["local_path"]] = record
            saved_for_query += 1
            downloaded_count += 1
            time.sleep(REQUEST_DELAY_SECONDS)

        LOGGER.info(
            "%s: saved %d candidate(s) for query '%s'",
            scientific_name,
            saved_for_query,
            search_query,
        )
        time.sleep(REQUEST_DELAY_SECONDS)

    return downloaded_count


def main() -> int:
    if CONTACT_EMAIL == "replace-with-your-email@example.com":
        LOGGER.warning(
            "Please replace CONTACT_EMAIL in the script with a real contact address."
        )

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)

    records = load_existing_manifest()
    total_downloaded = 0

    LOGGER.info("Project directory: %s", BASE_DIR)
    LOGGER.info("Image directory: %s", IMAGE_DIR)
    LOGGER.info("Existing manifest records: %d", len(records))

    for scientific_name, common_name, queries in SPECIES:
        try:
            total_downloaded += collect_species(
                scientific_name,
                common_name,
                queries,
                records,
            )
        except KeyboardInterrupt:
            LOGGER.warning("Interrupted by user; saving manifest collected so far.")
            break

    write_manifests(records)

    LOGGER.info("Collection finished.")
    LOGGER.info("New images downloaded: %d", total_downloaded)
    LOGGER.info("Total manifest records: %d", len(records))
    LOGGER.info("CSV manifest: %s", CSV_MANIFEST)
    LOGGER.info("JSON manifest: %s", JSON_MANIFEST)
    LOGGER.info(
        "All downloaded images remain pending human review. "
        "Check species identity, image quality, and licence terms."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        LOGGER.warning("Stopped.")
        raise SystemExit(130)
