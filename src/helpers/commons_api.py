"""HTTP session and Wikimedia Commons API access."""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Iterator
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .candidates import Candidate, conflicts_with_variant, parse_candidate
from .config import (
    COMMONS_API,
    LOGGER,
    MAXLAG_RETRIES,
    MAXLAG_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    SEARCH_PAGE_SIZE,
    THUMBNAIL_WIDTH,
)


def build_session(contact: str) -> requests.Session:
    """HTTP session with a descriptive User-Agent and conservative retries."""
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "FishfinderMediterraneanCards/0.2 "
            f"(educational photo research; contact: {contact})"
        )
    })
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


def api_get(session: requests.Session, params: dict[str, Any]) -> dict[str, Any]:
    """GET the MediaWiki API, honouring maxlag back-pressure."""
    full_params = {**params, "format": "json", "maxlag": MAXLAG_SECONDS}
    for attempt in range(1, MAXLAG_RETRIES + 1):
        response = session.get(COMMONS_API, params=full_params, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()
        error = payload.get("error")
        if not error:
            return payload
        if error.get("code") == "maxlag" and attempt < MAXLAG_RETRIES:
            wait = float(response.headers.get("Retry-After", MAXLAG_SECONDS))
            LOGGER.warning("Commons is lagged; waiting %.0fs (attempt %d)", wait, attempt)
            time.sleep(wait)
            continue
        raise RuntimeError(f"Commons API error: {error}")
    raise RuntimeError("Commons API stayed lagged; giving up")


def search_commons(
    session: requests.Session, search_term: str, max_pages: int, delay: float
) -> Iterator[dict[str, Any]]:
    """Yield file pages (with imageinfo) for a CirrusSearch term, following continuation."""
    params: dict[str, Any] = {
        "action": "query",
        "generator": "search",
        "gsrsearch": search_term,
        "gsrnamespace": 6,
        "gsrlimit": SEARCH_PAGE_SIZE,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiextmetadatalanguage": "en",
        "iiurlwidth": THUMBNAIL_WIDTH,
    }
    seen: set[int] = set()
    for _ in range(max_pages):
        payload = api_get(session, params)
        for page in payload.get("query", {}).get("pages", {}).values():
            pageid = page.get("pageid")
            if pageid in seen:
                continue
            seen.add(pageid)
            yield page
        if "continue" not in payload:
            break
        params.update(payload["continue"])
        time.sleep(delay)


def build_search_term(scientific_name: str, variant: str, by_category: bool) -> str:
    base = "filetype:bitmap "
    base += f'incategory:"{scientific_name}"' if by_category else f'"{scientific_name}"'
    return f"{base} {variant}".strip()


def gather_candidates(
    session: requests.Session,
    scientific_name: str,
    variant: str,
    by_category: bool,
    max_pages: int,
    delay: float,
    exclude_pageids: set[int],
) -> list[Candidate]:
    """Search once and return candidates that pass the metadata filters."""
    term = build_search_term(scientific_name, variant, by_category)
    basis = "category" if by_category else "text"
    LOGGER.info("Searching %s [%s]: %s", scientific_name, variant or "any", term)

    candidates: list[Candidate] = []
    rejected: Counter[str] = Counter()
    for page in search_commons(session, term, max_pages, delay):
        candidate, reason = parse_candidate(page, basis, scientific_name)
        if candidate is None:
            rejected[reason] += 1
        elif candidate.pageid in exclude_pageids:
            rejected["already collected"] += 1
        elif conflicts_with_variant(candidate, variant):
            rejected["text contradicts variant"] += 1
        else:
            candidates.append(candidate)

    summary = ", ".join(f"{reason} x{count}" for reason, count in rejected.most_common(6))
    LOGGER.info(
        "%s [%s] %s search: %d candidate(s); rejected: %s",
        scientific_name, variant or "any", basis, len(candidates), summary or "none",
    )
    return candidates
