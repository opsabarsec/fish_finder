"""Text and filename helpers."""

from __future__ import annotations

import html
import re
from typing import Any

_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def safe_filename(value: str, max_length: int = 100) -> str:
    """Return a Windows-safe filename component (never a path)."""
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", "_", value.strip())
    value = value.strip(" ._")[:max_length].rstrip(" ._")
    if not value:
        return "unnamed"
    if value.split(".")[0].lower() in _WINDOWS_RESERVED:
        value = f"_{value}"
    return value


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

