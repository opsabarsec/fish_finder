"""Build printable card sheets (PDF) from the database.

Two decks are written to ``fish_game/print/``:
- ``photo_cards.pdf``: front = fish photograph, back = card-back template + QR code. The QR
  carries what the matching name card shows (scientific name, common names, habitats), so a
  disputed pairing can be settled by scanning without spoiling the game in plain text.
- ``name_cards.pdf``: front = names and habitats, back = card-back template.

In both PDFs odd pages are fronts and even pages the matching backs (columns mirrored for
long-edge duplex). The latin name is printed in the page margin beside every placeholder, on
fronts and backs, so mismatched sheets are easy to spot.

Photos: only ``approved`` images are used unless ``--include-pending`` is given (draft mode;
those cards are marked DRAFT in the margin). Run from the project root::

    python main.py cards --include-pending
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from pathlib import Path

from .create_database import DB_PATH
from .fishfinder_species import ALLOWED_VARIANTS
from .helpers.card_data import (
    PHOTOS_PER_SPECIES,
    load_habitat_cards,
    load_images,
    load_species,
    select_photo_cards,
)
from .helpers.card_layout import PAGE_SIZES
from .helpers.card_render import (
    CardPair,
    DrawOptions,
    Face,
    build_pdf,
    habitat_back,
    habitat_front,
    load_back_template,
    name_front,
    photo_back,
    photo_front,
    plain_back,
)
from .helpers.config import BASE_DIR
from .helpers.progress import ProgressBar, configure_logging

LOGGER = logging.getLogger("fishfinder.cards")
GAME_DIR = BASE_DIR / "fish_game"
TEMPLATE_PATH = GAME_DIR / "images" / "Mediterranean Snorkel Card.png"
OUTPUT_DIR = GAME_DIR / "print"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build printable card sheets (PDF).")
    parser.add_argument("--include-pending", action="store_true",
                        help="draft mode: also use photos that have not been approved yet")
    parser.add_argument("--page", choices=sorted(PAGE_SIZES), default="letter",
                        help="paper size (default letter, as in the provided layout)")
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR, help="output folder")
    parser.add_argument("--per-species", type=int, default=PHOTOS_PER_SPECIES,
                        help=f"photo cards per species (default {PHOTOS_PER_SPECIES})")
    parser.add_argument("--no-credit", action="store_true",
                        help="do not print the photographer credit strip on photo fronts")
    parser.add_argument("--no-habitat-cards", action="store_true",
                        help="do not add the 4 environment cards to photo_cards.pdf")
    parser.add_argument("--no-cut-lines", action="store_true",
                        help="do not draw thin cut outlines around the cards")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args(argv)


def open_database(path: Path = DB_PATH) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path} (run: python main.py database)")
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(args.verbose)
    if args.per_species < 1:
        LOGGER.error("--per-species must be at least 1.")
        return 2
    try:
        conn = open_database()
        template = load_back_template(TEMPLATE_PATH)
    except (FileNotFoundError, OSError, ValueError, sqlite3.Error) as error:
        LOGGER.error("%s", error)
        return 2

    try:
        species_list = load_species(conn, ALLOWED_VARIANTS)
        images = load_images(conn, BASE_DIR)
        habitat_cards = [] if args.no_habitat_cards else load_habitat_cards(conn)
    finally:
        conn.close()

    selection = select_photo_cards(species_list, images, args.include_pending, args.per_species)
    if not selection.cards:
        approved = sum(1 for image in images if image.status == "approved")
        LOGGER.error(
            "No photos to print: %d approved image(s) in the database. Review images first, or "
            "use --include-pending for a draft.", approved,
        )
        return 2

    options = DrawOptions(cut_lines=not args.no_cut_lines, credit=not args.no_credit)
    page = PAGE_SIZES[args.page]

    photo_pairs = [
        CardPair(
            front=Face(
                photo_front(card, options), card.species.scientific_name,
                f"photo {card.number}/{args.per_species}"
                + (f" - {card.image.variant}" if card.image.variant else "") + " - FRONT",
                "DRAFT: photo not reviewed" if card.pending else "",
            ),
            back=Face(
                photo_back(card, template), card.species.scientific_name,
                f"photo {card.number}/{args.per_species} - BACK (QR)",
                "DRAFT: photo not reviewed" if card.pending else "",
            ),
        )
        for card in selection.cards
    ]
    # Environment cards fill the free slots after the last photo card (front: illustration,
    # back: the species list, so the list stays hidden while the card lies face up).
    habitat_pairs = [
        CardPair(
            front=Face(
                habitat_front(card), card.name_it, f"environment card - FRONT ({card.points} pt)"
            ),
            back=Face(habitat_back(card), card.name_it, "environment card - BACK (species list)"),
        )
        for card in habitat_cards
    ]
    name_pairs = [
        CardPair(
            front=Face(name_front(species), species.scientific_name, "name card - FRONT"),
            back=Face(plain_back(template), species.scientific_name, "name card - BACK"),
        )
        for species in species_list
    ]

    decks = [
        ("photo_cards.pdf", "Photo cards", photo_pairs + habitat_pairs),
        ("name_cards.pdf", "Name cards", name_pairs),
    ]
    written: list[tuple[Path, int, int]] = []
    sheets_total = sum(-(-len(pairs) // 8) for _, _, pairs in decks)
    with ProgressBar(sheets_total, "Sheets") as bar:
        for filename, title, pairs in decks:
            bar.set_detail(filename)
            path = args.out / filename

            def sheet_done(number: int, count: int, name: str = filename) -> None:
                bar.update(detail=f"{name} {number}/{count}")

            try:
                pages = build_pdf(
                    path, f"Mediterranean Fish - {title}", pairs, page, options, sheet_done
                )
            except OSError as error:
                LOGGER.error("Could not write %s (is it open in a PDF viewer?): %s", path, error)
                return 1
            written.append((path, len(pairs), pages))

    pending = sum(1 for card in selection.cards if card.pending)
    print("\n" + "=" * 72)
    print("CARD SHEETS" + (" (DRAFT)" if pending else ""))
    print("=" * 72)
    for path, cards, pages in written:
        print(f"{path}: {cards} cards, {pages} pages (odd = fronts, even = backs)")
    if habitat_pairs:
        print(f"Environment cards: {len(habitat_pairs)} (after the photo cards in photo_cards.pdf; "
              "front = illustration, back = species list)")
    print(f"Species: {len(species_list)} | photo cards: {len(selection.cards)} "
          f"({args.per_species} per species) | paper: {args.page}")
    if pending:
        print(f"DRAFT: {pending} photo card(s) use images NOT approved (marked in margin).")
    if selection.problems:
        print(f"Problems ({len(selection.problems)}):")
        for problem in selection.problems:
            print(f"  - {problem}")
    missing_primary = [s.scientific_name for s in species_list if s.primary is None]
    if missing_primary:
        print("No primary habitat in the database for: " + ", ".join(missing_primary))
    print("Print: duplex, flip on the LONG edge, 100% scale. Test one sheet first.")
    print("=" * 72)
    return 1 if selection.problems else 0


if __name__ == "__main__":
    sys.exit(main())
