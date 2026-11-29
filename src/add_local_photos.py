"""Register photos you added by hand to ``retrieved/images/<Scientific_name>/``.

    python main.py add-photos                      # all species folders
    python main.py add-photos --species "Boops boops" --credit "Your Name"
    python main.py database                        # then import them into SQLite

Files already in the manifest are left alone; new ones are validated (real image, big enough,
not a duplicate of an existing photo) and added to the manifest with source "User-provided"
and review status ``pending``. Your files are never renamed, moved or overwritten.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from .fishfinder_species import MasterDataError, load_species
from .helpers.config import BASE_DIR, IMAGE_DIR
from .helpers.config import PIL_FORMAT_MIME as _FORMAT_MIME
from .helpers.images import ImageValidationError, hash_file, validate_image_file
from .helpers.manifest import load_manifest, write_manifests
from .helpers.progress import configure_logging

LOGGER = logging.getLogger("fishfinder.local")
SOURCE_NAME = "User-provided"
IGNORED_SUFFIXES = {".part", ".tmp"}


def _relative(path: Path) -> str:
    try:
        return path.relative_to(BASE_DIR).as_posix()
    except ValueError:
        return path.as_posix()


def _detect_mime(path: Path) -> str:
    try:
        with Image.open(path) as image:
            mime = _FORMAT_MIME.get(image.format or "")
    except (OSError, SyntaxError) as error:
        raise ImageValidationError(f"not a decodable image: {error}") from error
    if mime is None:
        raise ImageValidationError("unsupported image format (use JPEG, PNG or WebP)")
    return mime


def make_row(
    scientific_name: str, common_name: str, path: Path, credit: str, licence: str,
    width: int, height: int, mime: str, size: int, sha256: str,
) -> dict[str, str]:
    return {
        "scientific_name": scientific_name,
        "common_name": common_name,
        "search_query": "user-provided",
        "variant": "",
        "variant_basis": "",
        "photo_slot": "",
        "identification_basis": "user-provided",
        "file_name": path.name,
        "local_path": _relative(path),
        "source_name": SOURCE_NAME,
        "source_page": "",
        "photographer": credit,
        "credit": credit,
        "licence": licence,
        "licence_family": "",
        "width": str(width),
        "height": str(height),
        "mime": mime,
        "file_size": str(size),
        "sha256": sha256,
        "flags": "user-provided",
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "review_status": "pending",
    }


def adopt(
    wanted: set[str] | None, credit: str, licence: str, image_dir: Path = IMAGE_DIR
) -> tuple[list[str], list[str]]:
    """Add unregistered photos to the manifest. Returns (added, problems)."""
    species = {s.scientific_name: s for s in load_species()}
    records = load_manifest()
    known_hashes = {row["sha256"] for row in records.values() if row.get("sha256")}
    added: list[str] = []
    problems: list[str] = []

    for folder in sorted(p for p in image_dir.iterdir() if p.is_dir()):
        name = folder.name.replace("_", " ")
        record = species.get(name)
        if record is None:
            problems.append(f"{folder.name}: folder does not match a species (skipped)")
            continue
        if wanted and name.lower() not in wanted:
            continue
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() in IGNORED_SUFFIXES:
                continue
            if _relative(path) in records:
                continue
            try:
                mime = _detect_mime(path)
                width, height, mime = validate_image_file(path, mime)
                sha256, size = hash_file(path)
            except (ImageValidationError, OSError) as error:
                problems.append(f"{_relative(path)}: not added ({error})")
                continue
            if sha256 in known_hashes:
                problems.append(f"{_relative(path)}: identical to a photo already registered")
                continue
            known_hashes.add(sha256)
            records[_relative(path)] = make_row(
                name, record.common_name_en, path, credit, licence, width, height, mime, size,
                sha256,
            )
            added.append(_relative(path))
            LOGGER.info("Added %s (%dx%d)", _relative(path), width, height)

    if added:
        write_manifests(records)
    return added, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Register hand-added photos in the manifest.")
    parser.add_argument("--species", nargs="+", metavar="NAME", help="only these species")
    parser.add_argument("--credit", default="", help="photographer/credit for the added photos")
    parser.add_argument("--licence", default="", help="licence text for the added photos, if known")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    configure_logging(args.verbose)
    wanted = {name.strip().lower() for name in args.species} if args.species else None
    try:
        added, problems = adopt(wanted, args.credit.strip(), args.licence.strip())
    except (MasterDataError, OSError) as error:
        LOGGER.error("%s", error)
        return 2
    print(f"Photos added to the manifest: {len(added)}")
    for path in added:
        print(f"  + {path}")
    for problem in problems:
        print(f"  ! {problem}")
    if added:
        print("Next: python main.py database   (imports them; review status is pending)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
