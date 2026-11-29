"""Review book: a PDF with one landscape page per species showing every candidate photo.

Reviewers flip through the book, compare the candidates side by side and note the ``#`` number
of each photo in the review sheet. It replaces opening 244 files one by one.
"""

from __future__ import annotations

import io
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import Color, white
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen.canvas import Canvas

CYAN = Color(0 / 255, 95 / 255, 124 / 255)
GREY = Color(0.45, 0.45, 0.45)
AMBER = Color(0.72, 0.38, 0.0)
GREEN = Color(0.1, 0.45, 0.2)
PAGE = landscape(letter)
MARGIN = 24.0
COLUMNS = 4
ROWS = 3
GAP = 10.0
THUMB_PIXELS = 800

# Scraper flag -> (plain-words warning, is it a warning?)
FLAG_WORDS: dict[str, tuple[str, bool]] = {
    "species-not-in-text": ("check species: file text does not name it", True),
    "identity-from-text-search": ("check species: found by text search", True),
    "variant-assumed": ("variant is a guess", True),
    "captive": ("maybe aquarium/captive", True),
    "multi-species-title": ("several species in title", True),
    "inaturalist-research-grade": ("iNaturalist community-verified", False),
}


def plain_flags(flags: str) -> list[tuple[str, bool]]:
    """Translate scraper flags into short plain-language notes (unknown flags are dropped)."""
    return [FLAG_WORDS[f] for f in dict.fromkeys(flags.split(";")) if f in FLAG_WORDS]


@dataclass(frozen=True)
class BookImage:
    image_id: int
    path: Path
    variant: str
    source: str
    width: int
    height: int
    flags: str


@dataclass(frozen=True)
class BookSpecies:
    name: str
    name_en: str
    clue: str
    variants: tuple[str, ...]
    images: list[BookImage]


def load_book_data(
    conn: sqlite3.Connection, base_dir: Path, variants: dict[str, tuple[str, ...]],
    image_ids: set[int] | None = None,
) -> list[BookSpecies]:
    """Book content; ``image_ids`` limits it to those photos (empty species are dropped)."""
    species: list[BookSpecies] = []
    for row in conn.execute("SELECT * FROM species ORDER BY id"):
        images = [
            BookImage(
                image_id=image["id"], path=base_dir / image["local_path"],
                variant=image["variant"] or "", source=image["source_name"],
                width=image["width"] or 0, height=image["height"] or 0,
                flags=image["flags"] or "",
            )
            for image in conn.execute(
                "SELECT * FROM images WHERE species_id = ? ORDER BY COALESCE(variant, ''), id",
                (row["id"],),
            )
        ]
        if image_ids is not None:
            images = [image for image in images if image.image_id in image_ids]
            if not images:
                continue
        species.append(BookSpecies(
            name=row["scientific_name"], name_en=row["common_name_en"] or "",
            clue=row["recognition_clue"] or "",
            variants=variants.get(row["scientific_name"], ()), images=images,
        ))
    return species


def _latin1(text: str) -> str:
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _thumbnail(path: Path) -> ImageReader | None:
    try:
        with Image.open(path) as source:
            image = source.convert("RGB")
    except OSError:
        return None
    image.thumbnail((THUMB_PIXELS, THUMB_PIXELS), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=78)
    buffer.seek(0)
    return ImageReader(buffer)


def _requirement(species: BookSpecies) -> str:
    if species.variants:
        extra = " + ".join(f"1 {variant}" for variant in species.variants)
        return f"Pick 3 photos: at least {extra}, plus 1 more"
    return "Pick the 3 best photos"


def _draw_header(canvas: Canvas, species: BookSpecies, number: int, total: int) -> float:
    width, height = PAGE
    canvas.setFillColor(CYAN)
    canvas.setFont("Helvetica-BoldOblique", 20)
    canvas.drawString(MARGIN, height - MARGIN - 16, _latin1(species.name))
    title_width = canvas.stringWidth(_latin1(species.name), "Helvetica-BoldOblique", 20)
    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 12)
    canvas.drawString(MARGIN + title_width + 10, height - MARGIN - 16, _latin1(species.name_en))
    canvas.setFont("Helvetica-Bold", 10)
    canvas.setFillColor(AMBER)
    canvas.drawRightString(width - MARGIN, height - MARGIN - 14, _requirement(species))
    canvas.setFillColor(Color(0.15, 0.15, 0.15))
    canvas.setFont("Helvetica", 9.5)
    y = height - MARGIN - 32
    clue_lines = simpleSplit(
        _latin1("Clue: " + species.clue), "Helvetica", 9.5, width - 2 * MARGIN
    )
    for line in clue_lines[:2]:
        canvas.drawString(MARGIN, y, line)
        y -= 11.5
    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawRightString(
        width - MARGIN, MARGIN - 12,
        f"{number}/{total} - note the # of each photo in the review sheet (column 'pick')",
    )
    return y - 4


def _draw_cell(canvas: Canvas, image: BookImage, x: float, y: float, w: float, h: float) -> None:
    caption_h = 36.0
    box_h = h - caption_h
    canvas.setFillColor(Color(0.93, 0.93, 0.93))
    canvas.rect(x, y + caption_h, w, box_h, stroke=0, fill=1)
    reader = _thumbnail(image.path)
    if reader is None:
        canvas.setFillColor(Color(0.7, 0.1, 0.1))
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawCentredString(x + w / 2, y + caption_h + box_h / 2, "file missing")
    else:
        iw, ih = reader.getSize()
        scale = min(w / iw, box_h / ih)
        dw, dh = iw * scale, ih * scale
        canvas.drawImage(reader, x + (w - dw) / 2, y + caption_h + (box_h - dh) / 2, dw, dh)

    badge = f"#{image.image_id}"
    canvas.setFillColor(CYAN)
    canvas.roundRect(x + 4, y + h - 22, canvas.stringWidth(badge, "Helvetica-Bold", 14) + 12, 18, 4,
                     stroke=0, fill=1)
    canvas.setFillColor(white)
    canvas.setFont("Helvetica-Bold", 14)
    canvas.drawString(x + 10, y + h - 18, badge)

    notes = plain_flags(image.flags)
    warnings = [text for text, is_warning in notes if is_warning]
    positives = [text for text, is_warning in notes if not is_warning]
    detail = " | ".join(part for part in (
        image.variant and f"stored: {image.variant}", image.source,
        image.width and f"{image.width}x{image.height}",
    ) if part)
    canvas.setFillColor(Color(0.15, 0.15, 0.15))
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(x + 1, y + caption_h - 9, _latin1(detail))
    line_y = y + caption_h - 19
    for text in warnings[:2]:
        canvas.setFillColor(AMBER)
        canvas.setFont("Helvetica-Bold", 7.5)
        canvas.drawString(x + 1, line_y, _latin1("! " + text))
        line_y -= 9
    if positives and len(warnings) < 2:
        canvas.setFillColor(GREEN)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(x + 1, line_y, _latin1("+ " + positives[0]))


def build_review_book(
    path: Path,
    species_list: list[BookSpecies],
    on_page: Callable[[int, int], None] | None = None,
) -> int:
    """Write the book; returns the number of pages."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".pdf.tmp")
    canvas = Canvas(str(temporary), pagesize=PAGE)
    canvas.setTitle("Fishfinder image review book")
    width, height = PAGE
    cell_w = (width - 2 * MARGIN - (COLUMNS - 1) * GAP) / COLUMNS
    per_page = COLUMNS * ROWS
    for number, species in enumerate(species_list, start=1):
        chunks = [
            species.images[start : start + per_page]
            for start in range(0, max(len(species.images), 1), per_page)
        ]
        for part, chunk in enumerate(chunks, start=1):
            top = _draw_header(canvas, species, number, len(species_list))
            if len(chunks) > 1:  # a species with more than one page of candidates
                canvas.setFillColor(GREY)
                canvas.setFont("Helvetica-Bold", 9)
                canvas.drawRightString(width - MARGIN, top + 2, f"page {part} of {len(chunks)}")
            cell_h = (top - MARGIN - (ROWS - 1) * GAP) / ROWS
            for index, image in enumerate(chunk):
                row, column = divmod(index, COLUMNS)
                x = MARGIN + column * (cell_w + GAP)
                y = top - (row + 1) * cell_h - row * GAP
                _draw_cell(canvas, image, x, y, cell_w, cell_h)
            canvas.showPage()
        if on_page:
            on_page(number, len(species_list))
    pages = canvas.getPageNumber() - 1
    canvas.save()
    temporary.replace(path)
    return pages
