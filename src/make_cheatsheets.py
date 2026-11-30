"""Build the species cheat sheets (PDF) from the database.

One card per species (30), 6 per landscape page, followed by a photo-credits page. Pictures are
the reviewed photographs (slot A, or both photos of a pair for the species with male/female or
adult/juvenile variants: *Chromis chromis*, *Coris julis*, *Thalassoma pavo*). Only ``approved``
images are used unless ``--include-pending`` is given. The text (distinctive signs, depth, size)
is in ``helpers/cheatsheet_text.py``; habitats come from the database. Run from the project root::

    python main.py cheatsheets
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .fishfinder_species import ALLOWED_VARIANTS
from .helpers.card_data import load_images, load_species, select_for_species
from .helpers.cheatsheet_render import (
    PAGE_SIZES,
    SheetCard,
    build_cheatsheet_pdf,
    credit_line,
)
from .helpers.cheatsheet_text import NOTES
from .helpers.config import BASE_DIR
from .helpers.progress import ProgressBar, configure_logging
from .make_cards import OUTPUT_DIR, open_database

LOGGER = logging.getLogger("fishfinder.cheatsheets")
OUTPUT_NAME = "cheat_sheets.pdf"
VARIANT_LABELS = {"adult": "Adult", "juvenile": "Juvenile", "male": "Male", "female": "Female"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the species cheat sheets (PDF).")
    parser.add_argument("--include-pending", action="store_true",
                        help="draft mode: also use photos that have not been approved yet")
    parser.add_argument("--page", choices=sorted(PAGE_SIZES), default="a4",
                        help="paper size, landscape (default a4)")
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR, help="output folder")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(args.verbose)
    try:
        conn = open_database()
    except FileNotFoundError as error:
        LOGGER.error("%s", error)
        return 2
    try:
        species_list = load_species(conn, ALLOWED_VARIANTS)
        images = load_images(conn, BASE_DIR)
    finally:
        conn.close()

    problems: list[str] = []
    cards: list[SheetCard] = []
    credits: list[str] = []
    for species in species_list:
        notes = NOTES.get(species.scientific_name)
        if notes is None:
            problems.append(f"{species.scientific_name}: no cheat-sheet text (cheatsheet_text.py)")
            continue
        count = max(len(species.variants), 1)
        photos, photo_problems = select_for_species(species, images, args.include_pending, count)
        problems.extend(photo_problems)
        if species.variants and {p.variant for p in photos} != set(species.variants):
            photos = photos[:1]  # a pair needs every variant (already reported above); show one
            labels = []
        else:
            labels = (
                [VARIANT_LABELS.get(p.variant or "", "") for p in photos]
                if species.variants else []
            )
        if not photos:
            problems.append(f"{species.scientific_name}: no photo for the cheat sheet")
        cards.append(SheetCard(species=species, notes=notes, photos=photos, labels=labels))
        for index, photo in enumerate(photos):
            credits.append(credit_line(species, photo, labels[index] if labels else ""))
    pending = sum(1 for card in cards for photo in card.photos if photo.status != "approved")

    path = args.out / OUTPUT_NAME
    pages_total = -(-len(cards) // 6)
    try:
        with ProgressBar(pages_total, "Pages") as bar:
            pages = build_cheatsheet_pdf(
                path, cards, credits, PAGE_SIZES[args.page],
                lambda number, count: bar.update(detail=f"page {number}/{count}"),
            )
    except OSError as error:
        LOGGER.error("Could not write %s (is it open in a PDF viewer?): %s", path, error)
        return 1

    print("\n" + "=" * 72)
    print("CHEAT SHEETS" + (" (DRAFT)" if pending else ""))
    print("=" * 72)
    print(f"{path}: {len(cards)} species, {pages} pages ({args.page} landscape, 6 cards per page, "
          "last page = photo credits)")
    if pending:
        print(f"DRAFT: {pending} photo(s) are NOT approved.")
    if problems:
        print(f"Problems ({len(problems)}):")
        for problem in problems:
            print(f"  - {problem}")
    print("=" * 72)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
