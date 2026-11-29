"""Reading and writing the CSV/JSON image manifests."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

from .config import CSV_FIELDS, CSV_MANIFEST, JSON_MANIFEST


def load_manifest(csv_path: Path = CSV_MANIFEST) -> dict[str, dict[str, str]]:
    """Load prior rows (keyed by local_path) so reruns preserve the catalogue."""
    if not csv_path.exists():
        return {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return {row["local_path"]: row for row in reader if row.get("local_path")}


def _atomic_write(path: Path, writer: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        writer(temporary)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def write_manifests(
    records: dict[str, dict[str, str]],
    csv_path: Path = CSV_MANIFEST,
    json_path: Path = JSON_MANIFEST,
) -> None:
    """Write the full catalogue as CSV and JSON, atomically."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(
        records.values(),
        key=lambda row: (
            row.get("scientific_name", ""),
            row.get("variant", ""),
            row.get("file_name", ""),
        ),
    )

    def write_csv(target: Path) -> None:
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    def write_json(target: Path) -> None:
        with target.open("w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)

    _atomic_write(csv_path, write_csv)
    _atomic_write(json_path, write_json)
