"""Fishfinder orchestrator: the single entry point for the project workflows.

Run from the project root (after ``python -m pip install -e .``)::

    python main.py scrape --dry-run --species "Chromis chromis"   # collect candidate photos
    python main.py add-photos                                     # register hand-added photos
    python main.py database                                       # create/update SQLite
    python main.py all --contact you@example.org                  # scrape, then import
    python main.py review export                                  # fill-in review spreadsheet
    python main.py review import --dry-run                        # check filled sheet, then import
    python main.py cards --include-pending                        # printable card PDFs
    python main.py cheatsheets                                    # species cheat sheets
    python main.py rules                                          # French rules sheet (PDF)

Any arguments after the sub-command are passed through to that step. ``all`` forwards them
to the scraper only. The database step is skipped if the scrape fails or is a dry run.
"""

from __future__ import annotations

import sys

from src import (
    add_local_photos,
    create_database,
    make_cards,
    make_cheatsheets,
    make_rules,
    review_sheet,
    scrape_fish_photos,
)

USAGE = (
    "usage: python main.py "
    "{scrape|add-photos|database|review|cards|cheatsheets|rules|all} [options]"
)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print(__doc__)
        return 0 if args else 2
    command, options = args[0], args[1:]

    if command == "scrape":
        return scrape_fish_photos.main(options)
    if command == "add-photos":
        return add_local_photos.main(options)
    if command == "database":
        return create_database.main()
    if command == "review":
        return review_sheet.main(options)
    if command == "rules":
        return make_rules.main(options)
    if command == "cards":
        return make_cards.main(options)
    if command == "cheatsheets":
        return make_cheatsheets.main(options)
    if command == "all":
        print("=== Step 1/2: collecting photos ===")
        status = scrape_fish_photos.main(options)
        if status != 0:
            return status
        if "--dry-run" in options:
            return 0
        print()
        print("=== Step 2/2: importing into the database ===")
        return create_database.main()
    print(f"Unknown command {command!r}\n{USAGE}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
