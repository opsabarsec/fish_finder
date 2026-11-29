"""iNaturalist source: research-grade observation photos via the public v1 API.

Compared with Commons, iNaturalist gives community-verified species identity
(``quality_grade=research``) and structured annotations for sex and life stage. Those
annotations are used for the male/female and adult/juvenile variants instead of guessing
from free text. Everything returned is only a *candidate*; all images stay pending review.

Licence policy: the licence of each *photo* is used (never the observation's). CC0, CC BY and
CC BY-SA are accepted like on Commons. CC BY-NC and CC BY-NC-SA are accepted too, because the
game is for personal use only; ``allow_noncommercial=False`` switches them off.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Iterator
from typing import Any

import requests

from .candidates import Candidate, score_candidate
from .config import LOGGER, MIN_LONG_SIDE, MIN_SHORT_SIDE, REQUEST_TIMEOUT_SECONDS

API_ROOT = "https://api.inaturalist.org/v1"
SOURCE_NAME = "iNaturalist"
FILE_TAG = "inat"
IDENTIFICATION_BASIS = "inaturalist-research-grade"
PER_PAGE = 50
MAX_PAGES = 4

# photo license_code -> (licence name, licence family, URL). The API does not report the
# licence version, so the name is version-less and the candidate is flagged.
_LICENCES: dict[str, tuple[str, str, str]] = {
    "cc0": ("CC0", "CC0", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "cc-by": ("CC BY", "CC-BY", "https://creativecommons.org/licenses/by/4.0/"),
    "cc-by-sa": ("CC BY-SA", "CC-BY-SA", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc-by-nc": ("CC BY-NC", "CC-BY-NC", "https://creativecommons.org/licenses/by-nc/4.0/"),
    "cc-by-nc-sa": (
        "CC BY-NC-SA", "CC-BY-NC-SA", "https://creativecommons.org/licenses/by-nc-sa/4.0/"
    ),
}
_NONCOMMERCIAL = {"cc-by-nc", "cc-by-nc-sa"}

# Variant -> (controlled term id, value id) from /v1/controlled_terms.
VARIANT_ANNOTATIONS: dict[str, tuple[int, int]] = {
    "female": (9, 10),
    "male": (9, 11),
    "adult": (1, 2),
    "juvenile": (1, 8),
}

_URL_SIZE = re.compile(r"/(square|small|medium|large|original)\.(jpe?g|png)$", re.IGNORECASE)
_taxon_cache: dict[str, int | None] = {}


def allowed_licence_codes(allow_noncommercial: bool) -> list[str]:
    return [code for code in _LICENCES if allow_noncommercial or code not in _NONCOMMERCIAL]


def original_photo_url(photo_url: str) -> tuple[str, str] | None:
    """Return (original-size URL, mime) for a standard iNaturalist photo URL, else None."""
    match = _URL_SIZE.search(photo_url)
    if not match:
        return None
    extension = match.group(2).lower()
    mime = "image/png" if extension == "png" else "image/jpeg"
    return _URL_SIZE.sub(rf"/original.{extension}", photo_url), mime


def _get_json(session: requests.Session, path: str, params: dict[str, Any]) -> dict[str, Any]:
    response = session.get(f"{API_ROOT}{path}", params=params, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Unexpected iNaturalist API response")
    return payload


def find_taxon_id(session: requests.Session, scientific_name: str, delay: float) -> int | None:
    """Exact-name taxon lookup (cached); None when iNaturalist has no active match."""
    key = scientific_name.casefold()
    if key in _taxon_cache:
        return _taxon_cache[key]
    payload = _get_json(session, "/taxa", {"q": scientific_name, "per_page": 10})
    time.sleep(delay)
    taxon_id = None
    for taxon in payload.get("results", []):
        if (taxon.get("name") or "").casefold() == key and taxon.get("is_active", True):
            taxon_id = int(taxon["id"])
            break
    _taxon_cache[key] = taxon_id
    return taxon_id


def parse_observation(
    observation: dict[str, Any],
    variant: str,
    allowed_codes: list[str],
) -> tuple[Candidate | None, str]:
    """Turn the first photo of an observation into a Candidate, or (None, reason)."""
    photos = observation.get("photos") or []
    if not photos:
        return None, "no photo"
    photo = photos[0]  # the identification photo; later photos are often context shots
    if photo.get("hidden") or photo.get("flags"):
        return None, "photo hidden or flagged"

    code = (photo.get("license_code") or "").lower()
    if code not in _LICENCES:
        return None, "photo licence not allowed"
    if code not in allowed_codes:
        return None, "non-commercial licence excluded"

    dimensions = photo.get("original_dimensions") or {}
    width = int(dimensions.get("width") or 0)
    height = int(dimensions.get("height") or 0)
    if width and height and (
        max(width, height) < MIN_LONG_SIDE or min(width, height) < MIN_SHORT_SIDE
    ):
        return None, "too small"

    attribution = (photo.get("attribution") or "").strip()
    if code != "cc0" and not attribution:
        return None, "no attribution text"

    resolved = original_photo_url(photo.get("url") or "")
    if resolved is None:
        return None, "unrecognised photo URL"
    url, mime = resolved

    licence_name, family, licence_url = _LICENCES[code]
    observation_id = str(observation.get("id", ""))
    details = [
        f"iNaturalist research-grade observation {observation_id}",
        observation.get("place_guess") or "",
        f"observed {observation.get('observed_on')}" if observation.get("observed_on") else "",
        observation.get("description") or "",
    ]
    candidate = Candidate(
        pageid=int(photo["id"]),
        title=f"iNaturalist photo {photo['id']}",
        url=url,
        thumb_url="",
        width=width,
        height=height,
        mime=mime,
        size_bytes=0,
        license_name=licence_name,
        license_family=family,
        license_url=licence_url,
        attribution_required="false" if family == "CC0" else "true",
        artist=attribution,
        credit=attribution,
        description="; ".join(part for part in details if part),
        categories="",
        identification_basis=IDENTIFICATION_BASIS,
        variant_basis="inaturalist-annotation" if variant else "",
        source_name=SOURCE_NAME,
        source_page=observation.get("uri")
        or f"https://www.inaturalist.org/observations/{observation_id}",
        source_id=str(photo["id"]),
        observation_id=observation_id,
        file_tag=FILE_TAG,
    )
    candidate.flags.append("inaturalist-research-grade")
    candidate.flags.append("licence-version-unspecified")
    if not (width and height):
        candidate.flags.append("dimensions-unchecked")
    candidate.score = score_candidate(candidate)
    return candidate, ""


def _iter_observations(
    session: requests.Session, params: dict[str, Any], max_pages: int, delay: float
) -> Iterator[dict[str, Any]]:
    for page in range(1, max_pages + 1):
        payload = _get_json(session, "/observations", {**params, "page": page})
        results = payload.get("results", [])
        yield from results
        time.sleep(delay)
        if len(results) < params["per_page"]:
            break


def gather_inaturalist_candidates(
    session: requests.Session,
    scientific_name: str,
    variant: str,
    want: int,
    delay: float,
    exclude_ids: set[str],
    allow_noncommercial: bool = True,
    max_pages: int = MAX_PAGES,
) -> list[Candidate]:
    """Search iNaturalist once and return up to ~2x ``want`` acceptable candidates."""
    LOGGER.info("Searching iNaturalist for %s [%s]", scientific_name, variant or "any")
    taxon_id = find_taxon_id(session, scientific_name, delay)
    if taxon_id is None:
        LOGGER.warning("iNaturalist: no active taxon named %s", scientific_name)
        return []

    codes = allowed_licence_codes(allow_noncommercial)
    params: dict[str, Any] = {
        "taxon_id": taxon_id,
        "photos": "true",
        "photo_license": ",".join(codes),
        "quality_grade": "research",
        "captive": "false",
        "order_by": "votes",
        "order": "desc",
        "per_page": PER_PAGE,
    }
    if variant:
        annotation = VARIANT_ANNOTATIONS.get(variant)
        if annotation is None:
            return []
        params["term_id"], params["term_value_id"] = annotation

    rejected: Counter[str] = Counter()
    candidates: list[Candidate] = []
    seen: set[str] = set()
    for observation in _iter_observations(session, params, max_pages, delay):
        candidate, reason = parse_observation(observation, variant, codes)
        if candidate is None:
            rejected[reason] += 1
        elif candidate.source_id in exclude_ids or candidate.source_id in seen:
            rejected["already collected"] += 1
        else:
            seen.add(candidate.source_id)
            candidates.append(candidate)
        if len(candidates) >= want * 2:
            break
    summary = ", ".join(f"{reason} x{count}" for reason, count in rejected.most_common(5))
    LOGGER.info(
        "%s [%s] iNaturalist: %d candidate(s); rejected: %s",
        scientific_name, variant or "any", len(candidates), summary or "none",
    )
    return candidates


__all__ = [
    "IDENTIFICATION_BASIS",
    "SOURCE_NAME",
    "VARIANT_ANNOTATIONS",
    "gather_inaturalist_candidates",
    "parse_observation",
]
