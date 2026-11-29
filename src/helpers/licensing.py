"""Licence classification (a preliminary metadata check, not legal advice)."""

from __future__ import annotations

import re

from .text import clean_metadata

# Preliminary metadata filter: CC0, public domain, CC BY and CC BY-SA (any version,
# including jurisdiction ports such as "CC BY-SA 3.0 de"). NC/ND variants and anything
# unrecognised are rejected. Not a legal determination.
_LICENSE_CC0 = re.compile(r"^cc0(?:[ -]1\.0)?$", re.IGNORECASE)
_LICENSE_PD = re.compile(r"^(?:public domain(?: mark)?(?: 1\.0)?|pdm(?: 1\.0)?)$", re.IGNORECASE)
_LICENSE_CC_BY = re.compile(
    r"^cc[ -]by(?P<sa>-sa)?[ -](?P<version>[1-4]\.\d)(?:[ -](?P<port>[a-z]{2,4}))?$",
    re.IGNORECASE,
)


def classify_license(license_name: str) -> str | None:
    """Return 'CC0', 'PD', 'CC-BY' or 'CC-BY-SA' for acceptable licences, else None."""
    name = clean_metadata(license_name)
    if _LICENSE_CC0.fullmatch(name):
        return "CC0"
    if _LICENSE_PD.fullmatch(name):
        return "PD"
    match = _LICENSE_CC_BY.fullmatch(name)
    if match:
        return "CC-BY-SA" if match.group("sa") else "CC-BY"
    return None


_MISSING_AUTHOR = re.compile(r"^(?:unknown|anonymous|n/?a|uploader|none)\b", re.IGNORECASE)


def has_usable_author(artist: str) -> bool:
    return bool(artist) and not _MISSING_AUTHOR.match(artist)

