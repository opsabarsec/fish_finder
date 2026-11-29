"""Build the rules sheet PDF (A4, one page, same look as the English and Italian sheets).

    python main.py rules                 # all three: EN, IT and FR sheets in fish_game/
    python main.py rules --lang fr       # one language

The text of the three languages lives in ``helpers/rules_text.py`` and describes the cards as
they are printed. The first time an existing sheet is replaced, the original is kept in
``legacy/rules_before_update/``.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
from pathlib import Path

from reportlab.lib.colors import Color, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from .helpers.config import BASE_DIR
from .helpers.progress import configure_logging
from .helpers.rules_text import ALL_RULES, FISH_GAME_DIR, Rules

LOGGER = logging.getLogger("fishfinder.rules")
BACKUP_DIR = BASE_DIR / "legacy" / "rules_before_update"

# Geometry and colours measured from Rules_Mediterranean_Fish_Game_EN_A4.pdf.
MARGIN = 42.9
BODY_SIZE, BODY_LEADING = 7.8, 9.7
HEADING_SIZE = 10.2
NOTE_SIZE = 6.9
TITLE_COLOUR = Color(0x08 / 255, 0x2B / 255, 0x43 / 255)
SUBTITLE_COLOUR = Color(0x42 / 255, 0x61 / 255, 0x74 / 255)
HEADING_COLOUR = Color(0x0E / 255, 0x68 / 255, 0x76 / 255)
NOTE_COLOUR = Color(0x52 / 255, 0x67 / 255, 0x77 / 255)


def build_rules_pdf(rules: Rules, path: Path) -> int:
    """Write the rules sheet; returns the number of pages (1 for the current text)."""
    width, height = A4
    text_width = width - 2 * MARGIN
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".pdf.tmp")
    canvas = Canvas(str(temporary), pagesize=A4)
    canvas.setTitle(rules.document_title)

    canvas.setFillColor(TITLE_COLOUR)
    canvas.setFont("Helvetica-Bold", 17)
    canvas.drawCentredString(width / 2, height - 47, rules.title)
    canvas.setFillColor(SUBTITLE_COLOUR)
    canvas.setFont("Helvetica", 8.5)
    canvas.drawCentredString(width / 2, height - 67, rules.subtitle)

    y = height - 88.0
    for heading, paragraph in rules.sections:
        canvas.setFillColor(HEADING_COLOUR)
        canvas.setFont("Helvetica-Bold", HEADING_SIZE)
        canvas.drawString(MARGIN, y, heading)
        y -= 15.5
        canvas.setFillColor(black)
        canvas.setFont("Helvetica", BODY_SIZE)
        for line in simpleSplit(paragraph, "Helvetica", BODY_SIZE, text_width):
            canvas.drawString(MARGIN, y, line)
            y -= BODY_LEADING
        y -= 13.0

    canvas.setFillColor(NOTE_COLOUR)
    canvas.setFont("Helvetica", NOTE_SIZE)
    y -= 4.0
    for line in simpleSplit(rules.note, "Helvetica", NOTE_SIZE, text_width):
        canvas.drawString(MARGIN, y, line)
        y -= 8.6
    if y < 30:
        raise ValueError("The rules text does not fit on one page.")
    canvas.showPage()
    pages = canvas.getPageNumber() - 1
    canvas.save()
    temporary.replace(path)
    return pages


def backup_original(path: Path, backup_dir: Path = BACKUP_DIR) -> bool:
    """Keep the first version of an existing sheet before it is replaced. True if copied."""
    target = backup_dir / path.name
    if not path.is_file() or target.exists():
        return False
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the rules sheets (PDF).")
    parser.add_argument("--lang", choices=[rules.code for rules in ALL_RULES],
                        help="only this language (default: en, it and fr)")
    parser.add_argument("--out-dir", type=Path, default=FISH_GAME_DIR)
    args = parser.parse_args(argv)
    configure_logging(False)
    for rules in ALL_RULES:
        if args.lang and rules.code != args.lang:
            continue
        path = args.out_dir / rules.filename
        try:
            if args.out_dir == FISH_GAME_DIR and backup_original(path):
                print(f"Original kept: {BACKUP_DIR / path.name}")
            pages = build_rules_pdf(rules, path)
        except (OSError, ValueError) as error:
            LOGGER.error("%s: %s", rules.filename, error)
            return 1
        print(f"Rules written: {path} ({pages} page)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
