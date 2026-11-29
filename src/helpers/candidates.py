"""Candidate model, parsing, scoring and ranking."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .config import ALLOWED_MIME, MIN_LONG_SIDE, MIN_SHORT_SIDE
from .licensing import classify_license, has_usable_author
from .text import metadata_value


@dataclass
class Candidate:
    """A Commons file that passed the metadata filters."""

    pageid: int
    title: str
    url: str
    thumb_url: str
    width: int
    height: int
    mime: str
    size_bytes: int
    license_name: str
    license_family: str
    license_url: str
    attribution_required: str
    artist: str
    credit: str
    description: str
    categories: str
    identification_basis: str = "category"
    variant_basis: str = ""  # "" -> query-suggested; "assumed-default" for unqualified pool
    source_name: str = "Wikimedia Commons"
    source_page: str = ""  # "" -> derived from the Commons title
    source_id: str = ""  # external photo id for non-Commons sources
    observation_id: str = ""
    file_tag: str = ""  # filename marker for non-Commons sources, e.g. "inat"
    score: float = 0.0
    flags: list[str] = field(default_factory=list)



# Identification bases that rest on curated classification (Commons species category,
# iNaturalist research grade), as opposed to a keyword match in free text.
TRUSTED_IDENTIFICATION = {"category", "inaturalist-research-grade"}

# Content that is almost never a useful identification photo (EN/FR/IT/ES keywords).
_UNWANTED_CONTENT = re.compile(
    r"\b(fillets?|filleted|cooked|grilled|fried|dish|dishes|plate|recipe|market|fishmonger|"
    r"fishing|caught|catch|surfcasting|angler|p[êe]che|pesca|dead|restaurant|menu|food|"
    r"cuisine|stamp|drawing|illustrations?|painting|diagram|map|skeleton|fossil|preserved|"
    r"taxidermy|lithograph\w*|chromolithograph\w*|engravings?|biodiversity heritage|"
    r"[ée]tal|poissonnier|poissonnerie|march[ée]|pescheria|pescivendolo|mercato|"
    r"pescader[ií]a|mercado|supermarket|supermercato|cuisson|cucina|ricetta|recette)\b",
    re.IGNORECASE,
)
# Captive or farmed animals: identifiable, but not the snorkelling context the cards need.
_CAPTIVE = re.compile(
    r"\b(aquarium|aquaria|zoo|sea ?life|oceanarium|oc[ée]anopolis|acquario|farm\w*|"
    r"aquaculture|pisciculture|hatchery|bassin|tank|pond)\b",
    re.IGNORECASE,
)
_FEMALE_WORDS = re.compile(r"\b(females?|femelles?|femmine?|femmina|hembras?)\b", re.IGNORECASE)
_MALE_WORDS = re.compile(r"\b(males?|m[âa]les?|maschi\w*|machos?)\b", re.IGNORECASE)
_UNDERWATER = re.compile(
    r"\b(underwater|snorkel\w*|scuba|diving|dive|reef|posidonia|seagrass)\b", re.IGNORECASE
)
# "Genus species (Author, 1758)" - several of these in one title means a multi-species scene.
_BINOMIAL_WITH_AUTHOR = re.compile(r"\b[A-Z][a-z]+ [a-z]{3,} \([A-Z][^)]*\d{4}\)")
JUVENILE_WORDS = re.compile(r"\b(juv\w*|giovan\w*|jeune\w*|young|fry)\b", re.IGNORECASE)


def names_species(text: str, scientific_name: str) -> bool:
    """True if the text contains the full binomial (case-insensitive, any whitespace)."""
    parts = scientific_name.split()
    if not parts:
        return False
    pattern = r"\b" + r"\s+".join(re.escape(part) for part in parts) + r"\b"
    return bool(re.search(pattern, text, re.IGNORECASE))


def parse_candidate(
    page: dict[str, Any],
    identification_basis: str = "category",
    scientific_name: str = "",
) -> tuple[Candidate | None, str]:
    """Convert a Commons API page into a Candidate, or return (None, reason)."""
    infos = page.get("imageinfo") or []
    if not infos:
        return None, "no imageinfo"
    info = infos[0]
    metadata = info.get("extmetadata", {}) or {}

    mime = info.get("mime", "")
    if mime not in ALLOWED_MIME:
        return None, f"unsupported type {mime or 'unknown'}"

    width = int(info.get("width") or 0)
    height = int(info.get("height") or 0)
    if max(width, height) < MIN_LONG_SIDE or min(width, height) < MIN_SHORT_SIDE:
        return None, "too small"

    license_name = metadata_value(metadata, "LicenseShortName")
    family = classify_license(license_name)
    if family is None:
        return None, f"licence not allowed: {license_name or 'missing'}"

    if metadata_value(metadata, "NonFree").lower() in {"true", "1", "yes"}:
        return None, "marked non-free"

    artist = metadata_value(metadata, "Artist")
    if family in {"CC-BY", "CC-BY-SA"} and not has_usable_author(artist):
        return None, "no usable author for attribution"

    url = info.get("url", "")
    if not url:
        return None, "no file URL"

    candidate = Candidate(
        pageid=int(page.get("pageid") or 0),
        title=page.get("title", ""),
        url=url,
        thumb_url=info.get("thumburl", ""),
        width=width,
        height=height,
        mime=mime,
        size_bytes=int(info.get("size") or 0),
        license_name=license_name,
        license_family=family,
        license_url=metadata_value(metadata, "LicenseUrl"),
        attribution_required=metadata_value(metadata, "AttributionRequired"),
        artist=artist,
        credit=metadata_value(metadata, "Credit"),
        description=metadata_value(metadata, "ImageDescription"),
        categories=metadata_value(metadata, "Categories"),
        identification_basis=identification_basis,
    )
    candidate.score = score_candidate(candidate)
    text = f"{candidate.title} {candidate.description} {candidate.categories}"
    unwanted = _UNWANTED_CONTENT.search(text)
    if unwanted:
        return None, f"non-photo/food keyword ({unwanted.group(0).lower()})"
    if _CAPTIVE.search(text):
        candidate.flags.append("captive")
    if len(_BINOMIAL_WITH_AUTHOR.findall(candidate.title)) >= 2:
        candidate.flags.append("multi-species-title")
    # Categories are excluded: a category hit is in the species category by definition.
    # Text-search hits must name the species in the title; descriptions often only
    # mention it in passing (e.g. a comparison with another fish).
    named_in = (
        candidate.title
        if identification_basis != "category"
        else f"{candidate.title} {candidate.description}"
    )
    if scientific_name and not names_species(named_in, scientific_name):
        if identification_basis != "category":
            # A text hit that never names the species is just a keyword match
            # (e.g. another fish that is "juvenile").
            return None, "species not named in title"
        candidate.flags.append("species-not-in-text")
        candidate.score = round(candidate.score - 5.0, 2)
    if identification_basis != "category":
        candidate.flags.append("identity-from-text-search")
    return candidate, ""


def score_candidate(candidate: Candidate) -> float:
    """Heuristic ranking for review order. Higher is better; not a quality guarantee."""
    # Resolution matters up to a print-sufficient level; beyond ~6 MP it no longer helps.
    score = min(candidate.width * candidate.height / 1_000_000, 6.0)

    ratio = max(candidate.width, candidate.height) / max(min(candidate.width, candidate.height), 1)
    if 1.2 <= ratio <= 2.2:
        score += 1.0
    if candidate.height > candidate.width:
        score -= 3.0  # cards are landscape and the photo is centre-cropped: portrait loses ~50%

    haystack = f"{candidate.title} {candidate.description} {candidate.categories}"
    if _UNDERWATER.search(haystack):
        score += 4.0
    if _CAPTIVE.search(haystack):
        score -= 4.0
    if len(_BINOMIAL_WITH_AUTHOR.findall(candidate.title)) >= 2:
        score -= 4.0
    score += 3.0 if candidate.identification_basis in TRUSTED_IDENTIFICATION else 0.0
    return round(score, 2)


def conflicts_with_variant(candidate: Candidate, variant: str) -> bool:
    """True if the file's own text names the *opposite* sex (e.g. 'female' in a male query).

    'male' is a substring of 'female', so a plain text search for one returns the other.
    This only removes clear contradictions; it does not verify the variant.
    """
    text = f"{candidate.title} {candidate.description}"
    says_female = bool(_FEMALE_WORDS.search(text))
    says_male = bool(_MALE_WORDS.search(text))
    if variant == "male":
        return says_female and not says_male
    if variant == "female":
        return says_male and not says_female
    return False


def normalise_artist(artist: str) -> str:
    return re.sub(r"\s+", " ", artist).strip().lower()


def order_diverse(candidates: list[Candidate]) -> list[Candidate]:
    """Order by score but spread photographers: best of each first, then second, ..."""
    remaining = sorted(candidates, key=lambda item: item.score, reverse=True)
    ordered: list[Candidate] = []
    taken: Counter[str] = Counter()
    limit = 1
    while remaining:
        deferred = []
        for candidate in remaining:
            key = normalise_artist(candidate.artist)
            if taken[key] < limit:
                ordered.append(candidate)
                taken[key] += 1
            else:
                deferred.append(candidate)
        remaining = deferred
        limit += 1
    return ordered
