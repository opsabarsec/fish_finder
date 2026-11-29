"""
Collect candidate Mediterranean fish photographs from Wikimedia Commons.

Species come from the master spreadsheet (see ``fishfinder_species.py``). This script
only *collects candidates*: it never verifies species identity and it never approves an
image. Every image is written to the manifest with ``review_status = pending``.

Project layout (all paths are relative to this script):
    fishfinder/
        main.py                 (orchestrator)
        src/scrape_fish_photos.py
        src/helpers/            (config, candidates, commons_api, images, manifest, ...)
        retrieved/
            images/<Scientific_name>/<species>_<variant>_<pageid>.<ext>
            metadata/image_manifest.csv
            metadata/image_manifest.json

Install and run from the project root:
    python -m pip install -e .
    python main.py scrape --contact you@example.org --dry-run
    python main.py scrape --contact you@example.org --species "Chromis chromis"

The contact address is read from --contact, else the FISHFINDER_CONTACT environment
variable, else FISHFINDER_CONTACT in a project-root `.env` file (git-ignored). It is
sent in the HTTP User-Agent as Wikimedia's API policy requires.

Important:
- Review every image and its individual licence before printing or distributing.
- A variant (adult/juvenile, male/female) is only *suggested by the search query*; a
  reviewer must confirm it.
- Licence filtering here is a preliminary metadata check, not a legal determination.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from .fishfinder_species import MasterDataError, SpeciesRecord, load_species
from .helpers.candidates import JUVENILE_WORDS, Candidate, order_diverse
from .helpers.commons_api import build_session, gather_candidates
from .helpers.config import (
    BASE_DIR,
    CATEGORY_SEARCH_PAGES,
    CONTACT_ENV_VAR,
    CSV_MANIFEST,
    DEFAULT_DELAY_SECONDS,
    DEFAULT_POOL_SIZE,
    IMAGE_DIR,
    LOGGER,
    MAX_IMAGE_SIZE_MB,
    SOURCE_NAME,
    TEXT_SEARCH_PAGES,
    VARIANT_POOL_FRACTION,
)
from .helpers.images import (
    ImageInfo,
    ImageValidationError,
    download_to_part,
    hash_file,
    image_filename,
    validate_image_file,
)
from .helpers.inaturalist import SOURCE_NAME as INAT_SOURCE_NAME
from .helpers.inaturalist import gather_inaturalist_candidates
from .helpers.manifest import load_manifest, write_manifests
from .helpers.progress import (
    ProgressBar,
    RunStats,
    VariantResult,
    configure_logging,
    print_report,
)
from .helpers.text import safe_filename


def project_relative(path: Path) -> str:
    try:
        return path.relative_to(BASE_DIR).as_posix()
    except ValueError:
        return path.as_posix()


def make_record(
    species: SpeciesRecord,
    candidate: Candidate,
    variant: str,
    search_query: str,
    destination: Path,
    info: ImageInfo,
    download_kind: str,
    extra_flags: list[str],
) -> dict[str, str]:
    commons = candidate.source_name == SOURCE_NAME
    page_url = candidate.source_page or "https://commons.wikimedia.org/wiki/" + quote(
        candidate.title.replace(" ", "_"), safe=":_()"
    )
    return {
        "scientific_name": species.scientific_name,
        "common_name": species.common_name_en,
        "search_query": search_query,
        "variant": variant,
        "variant_basis": (candidate.variant_basis or "query-suggested") if variant else "",
        "photo_slot": "",
        "identification_basis": candidate.identification_basis,
        "file_name": destination.name,
        "local_path": project_relative(destination),
        "pageid": str(candidate.pageid) if commons else "",
        "source_id": candidate.source_id,
        "observation_id": candidate.observation_id,
        "commons_title": candidate.title if commons else "",
        "source_name": candidate.source_name,
        "source_page": page_url,
        "original_image_url": candidate.url,
        "download_kind": download_kind,
        "photographer": candidate.artist,
        "credit": candidate.credit,
        "licence": candidate.license_name,
        "licence_family": candidate.license_family,
        "licence_url": candidate.license_url,
        "attribution_required": candidate.attribution_required,
        "description": candidate.description[:500],
        "width": str(info.width),
        "height": str(info.height),
        "mime": info.mime,
        "file_size": str(info.file_size),
        "sha256": info.sha256,
        "score": f"{candidate.score:.2f}",
        "flags": ";".join(dict.fromkeys(candidate.flags + extra_flags)),
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "review_status": "pending",
    }


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------

def plan_queries(species: SpeciesRecord, pool_size: int) -> list[tuple[str, int, bool]]:
    """Return (variant, pool, allow_unqualified_fallback) plans.

    Variant species get one query per variant. 'adult' is the unmarked default on Commons
    (files rarely say "adult"), so it may fall back to the plain category pool, labelled
    'assumed-default' for the reviewer. It runs last so specific variants claim their files
    first. Other variants (juvenile, male, female) never fall back to unqualified results.
    """
    if species.variants:
        per_variant = max(1, math.ceil(pool_size * VARIANT_POOL_FRACTION))
        plans = [(variant, per_variant, variant == "adult") for variant in species.variants]
        return sorted(plans, key=lambda plan: plan[2])
    return [("", pool_size, False)]


def collect_candidate(
    session: requests.Session,
    species: SpeciesRecord,
    candidate: Candidate,
    variant: str,
    records: dict[str, dict[str, str]],
    known_hashes: set[str],
    delay: float,
) -> bool:
    """Download (or adopt an existing orphan file for) one candidate. True if recorded."""
    species_dir = IMAGE_DIR / safe_filename(species.scientific_name)
    destination = species_dir / image_filename(
        species.scientific_name, variant, candidate.source_id or candidate.pageid,
        candidate.mime, candidate.file_tag,
    )
    search_query = f"{species.scientific_name} {variant}".strip()

    # Orphan recovery: file exists (earlier run crashed before the manifest was saved).
    if destination.exists():
        try:
            width, height, mime = validate_image_file(destination, candidate.mime)
            sha256, size = hash_file(destination)
        except ImageValidationError as error:
            LOGGER.error(
                "COLLISION %s: file exists but is invalid (%s); not overwriting - "
                "remove it manually to retry", destination.name, error,
            )
            return False
        info = ImageInfo(sha256, size, width, height, mime)
        records[project_relative(destination)] = make_record(
            species, candidate, variant, search_query, destination, info, "recovered",
            ["recovered-existing-file"],
        )
        known_hashes.add(sha256)
        LOGGER.warning("RECOVERED %s: existing file adopted into manifest", destination.name)
        return True

    use_thumbnail = candidate.size_bytes > MAX_IMAGE_SIZE_MB * 1024 * 1024 and candidate.thumb_url
    download_url = candidate.thumb_url if use_thumbnail else candidate.url
    download_kind = "thumbnail" if use_thumbnail else "original"

    species_dir.mkdir(parents=True, exist_ok=True)
    part_path = destination.with_suffix(destination.suffix + ".part")
    try:
        LOGGER.info(
            "Downloading %s (%dx%d, %s, %s) -> %s",
            candidate.title, candidate.width, candidate.height, candidate.license_name,
            download_kind, destination.name,
        )
        info = download_to_part(session, download_url, part_path, candidate.mime)
        if info.sha256 in known_hashes:
            LOGGER.info("SKIPPED duplicate content (sha256 already collected): %s", candidate.title)
            return False
        os.replace(part_path, destination)
    except (requests.RequestException, ImageValidationError, OSError) as error:
        LOGGER.error("FAILED %s: %s", candidate.title, error)
        return False
    finally:
        if part_path.exists():
            part_path.unlink()
        time.sleep(delay)

    flags = list(candidate.flags)
    if use_thumbnail:
        flags.append("thumbnail-used-original-over-size-limit")
    records[project_relative(destination)] = make_record(
        species, candidate, variant, search_query, destination, info, download_kind, flags
    )
    known_hashes.add(info.sha256)
    return True


def print_dry_run(species: SpeciesRecord, variant: str, ranked: list[Candidate], need: int) -> None:
    label = f"{species.scientific_name} [{variant or 'any'}]"
    print(f"\n{label}: would download up to {need} of {len(ranked)} candidate(s)")
    for candidate in ranked[:need]:
        flags = f" flags={','.join(candidate.flags)}" if candidate.flags else ""
        print(
            f"  score={candidate.score:5.2f} {candidate.width}x{candidate.height} "
            f"{candidate.license_name:<14} {candidate.identification_basis:<8} "
            f"{candidate.title} | {candidate.artist[:40]}{flags}"
        )


def collect_species(
    session: requests.Session,
    species: SpeciesRecord,
    records: dict[str, dict[str, str]],
    pool_size: int,
    delay: float,
    dry_run: bool,
    save: Any,
    stats: RunStats | None = None,
    on_progress: Any = None,
    sources: tuple[str, ...] = ("commons", "inaturalist"),
    allow_noncommercial: bool = True,
) -> int:
    """Collect candidates for one species. Returns the number of new records.

    ``stats`` receives one VariantResult per variant query; ``on_progress(text)`` is called
    with a short status string while searching and downloading.
    """
    stats = stats if stats is not None else RunStats(dry_run=dry_run)
    notify = on_progress or (lambda text: None)
    added = 0
    known_pageids = {int(row["pageid"]) for row in records.values() if row.get("pageid")}
    known_hashes = {row["sha256"] for row in records.values() if row.get("sha256")}
    known_inat_ids = {
        row["source_id"] for row in records.values()
        if row.get("source_name") == INAT_SOURCE_NAME and row.get("source_id")
    }

    for variant, pool, allow_fallback in plan_queries(species, pool_size):
        have = sum(
            1
            for row in records.values()
            if row.get("scientific_name") == species.scientific_name
            and (row.get("variant") or "") == variant
        )
        need = pool - have
        if need <= 0:
            LOGGER.info("%s [%s]: pool already full (%d)", species.scientific_name,
                        variant or "any", have)
            stats.results.append(VariantResult(
                species.scientific_name, variant, pool, 0, 0, f"already have {have}"))
            continue

        notify(f"{species.scientific_name} [{variant or 'any'}]: searching")
        candidates: list[Candidate] = []
        try:
            if "commons" in sources:
                candidates = gather_candidates(
                    session, species.scientific_name, variant, True,
                    CATEGORY_SEARCH_PAGES, delay, known_pageids,
                )
                time.sleep(delay)
                if len(candidates) < need:
                    LOGGER.info("Category search gave too few candidates; adding text search")
                    seen = known_pageids | {candidate.pageid for candidate in candidates}
                    candidates += gather_candidates(
                        session, species.scientific_name, variant, False,
                        TEXT_SEARCH_PAGES, delay, seen,
                    )
                    time.sleep(delay)
            if "inaturalist" in sources and len(candidates) < need:
                LOGGER.info("%s [%s]: %d candidate(s) for %d slot(s); trying iNaturalist",
                            species.scientific_name, variant or "any", len(candidates), need)
                candidates += gather_inaturalist_candidates(
                    session, species.scientific_name, variant, need - len(candidates),
                    delay, known_inat_ids, allow_noncommercial,
                )
            if allow_fallback and len(candidates) < need:
                LOGGER.info("%s [%s]: using the unqualified category pool (variant is an "
                            "assumption the reviewer must confirm)",
                            species.scientific_name, variant)
                seen = known_pageids | {candidate.pageid for candidate in candidates}
                for candidate in gather_candidates(
                    session, species.scientific_name, "", True,
                    CATEGORY_SEARCH_PAGES, delay, seen,
                ):
                    if JUVENILE_WORDS.search(f"{candidate.title} {candidate.description}"):
                        continue  # probably a juvenile; leave it for the juvenile query
                    candidate.variant_basis = "assumed-default"
                    candidate.flags.append("variant-assumed")
                    candidates.append(candidate)
                time.sleep(delay)
        except (requests.RequestException, RuntimeError, ValueError) as error:
            LOGGER.error("Search failed for %s [%s]: %s", species.scientific_name,
                         variant or "any", error)
            stats.results.append(VariantResult(
                species.scientific_name, variant, need, 0, 0, "SEARCH FAILED (see log)"))
            continue

        ranked = order_diverse(candidates)
        if not ranked:
            LOGGER.warning("%s [%s]: no candidates passed the filters",
                           species.scientific_name, variant or "any")
            stats.results.append(VariantResult(
                species.scientific_name, variant, need, 0, 0, "no usable candidates"))
            continue

        if dry_run:
            print_dry_run(species, variant, ranked, need)
            stats.results.append(VariantResult(
                species.scientific_name, variant, need, len(ranked), min(need, len(ranked))))
            # Reserve these files so another variant of the same species does not list them.
            known_pageids.update(c.pageid for c in ranked[:need] if not c.source_id)
            known_inat_ids.update(c.source_id for c in ranked[:need] if c.source_id)
            continue

        got = 0
        for candidate in ranked:
            if got >= need:
                break
            notify(f"{species.scientific_name} [{variant or 'any'}]: downloading {got + 1}/{need}")
            if collect_candidate(session, species, candidate, variant, records,
                                 known_hashes, delay):
                got += 1
                added += 1
                if candidate.source_id:
                    known_inat_ids.add(candidate.source_id)
                else:
                    known_pageids.add(candidate.pageid)
                stats.new_rows.append(list(records.values())[-1])
                save()
        LOGGER.info("%s [%s]: saved %d new image(s) (target %d)", species.scientific_name,
                    variant or "any", got, need)
        note = "" if got >= need else "fewer usable candidates than target"
        stats.results.append(VariantResult(
            species.scientific_name, variant, need, len(ranked), got, note))
    return added


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect candidate fish photographs from Wikimedia Commons."
    )
    parser.add_argument("--contact", help=f"contact email for the User-Agent "
                        f"(or set {CONTACT_ENV_VAR})")
    parser.add_argument("--dry-run", action="store_true",
                        help="search and list candidates; download and write nothing")
    parser.add_argument("--species", nargs="+", metavar="NAME",
                        help="only these scientific names (default: all)")
    parser.add_argument("--pool-size", type=int, default=DEFAULT_POOL_SIZE,
                        help=f"candidates per species (default {DEFAULT_POOL_SIZE})")
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS,
                        help=f"seconds between requests (default {DEFAULT_DELAY_SECONDS})")
    parser.add_argument("--sources", nargs="+", choices=["commons", "inaturalist"],
                        default=["commons", "inaturalist"],
                        help="image sources to query (default: both; iNaturalist is only "
                             "asked when Commons cannot fill a variant's target)")
    parser.add_argument("--no-noncommercial", action="store_true",
                        help="exclude CC BY-NC / CC BY-NC-SA photos (iNaturalist)")
    parser.add_argument("--verbose", action="store_true", help="debug logging")
    return parser.parse_args(argv)


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ENV_FILE = BASE_DIR / ".env"


def read_dotenv(path: Path = ENV_FILE) -> dict[str, str]:
    """Parse simple KEY=VALUE lines (comments, `export`, and quotes allowed)."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        LOGGER.warning("Could not read %s: %s", path.name, error)
        return {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key:
            values[key] = value
    return values


def resolve_contact(cli_value: str | None, env_file: Path | None = None) -> str | None:
    """Contact precedence: --contact, then real environment variable, then .env file."""
    contact = (
        cli_value
        or os.environ.get(CONTACT_ENV_VAR, "")
        or read_dotenv(env_file or ENV_FILE).get(CONTACT_ENV_VAR, "")
    ).strip()
    if not _EMAIL.fullmatch(contact) or contact.lower().endswith("example.com"):
        return None
    return contact


def select_species(
    all_species: list[SpeciesRecord], names: list[str] | None
) -> list[SpeciesRecord]:
    if not names:
        return all_species
    wanted = {name.strip().lower() for name in names}
    chosen = [item for item in all_species if item.scientific_name.lower() in wanted]
    unknown = wanted - {item.scientific_name.lower() for item in chosen}
    if unknown:
        raise ValueError(f"Unknown species (not in master spreadsheet): {sorted(unknown)}")
    return chosen


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(args.verbose)

    contact = resolve_contact(args.contact)
    if contact is None:
        LOGGER.error(
            "A real contact email is required: use --contact, or set %s in the environment "
            "or in %s.", CONTACT_ENV_VAR, ENV_FILE.name,
        )
        return 2
    if args.pool_size < 1:
        LOGGER.error("--pool-size must be at least 1.")
        return 2

    try:
        species_list = select_species(load_species(), args.species)
    except (MasterDataError, ValueError) as error:
        LOGGER.error("%s", error)
        return 2

    records = load_manifest()
    LOGGER.info("Project directory: %s", BASE_DIR)
    LOGGER.info("Species selected: %d | existing manifest records: %d%s",
                len(species_list), len(records), " | DRY RUN" if args.dry_run else "")

    manifest_failed = False

    def save() -> None:
        nonlocal manifest_failed
        try:
            write_manifests(records)
            manifest_failed = False
        except OSError as error:
            manifest_failed = True
            LOGGER.error("Could not write manifest (is it open in Excel?): %s", error)

    session = build_session(contact)
    stats = RunStats(dry_run=args.dry_run)
    interrupted = False
    with ProgressBar(len(species_list), "Species") as bar:
        try:
            for species in species_list:
                bar.set_detail(species.scientific_name)
                collect_species(
                    session, species, records, args.pool_size, args.delay, args.dry_run, save,
                    stats, bar.set_detail, tuple(args.sources), not args.no_noncommercial,
                )
                saved = sum(result.saved for result in stats.results)
                bar.update(detail=f"| images {'found' if args.dry_run else 'saved'}: {saved}")
        except KeyboardInterrupt:
            interrupted = True
            LOGGER.warning("Interrupted; manifest already holds everything collected so far.")

    if not args.dry_run:
        save()
    print_report(stats, len(records), IMAGE_DIR, CSV_MANIFEST, interrupted)
    if interrupted:
        return 130
    return 1 if manifest_failed else 0


if __name__ == "__main__":
    sys.exit(main())
