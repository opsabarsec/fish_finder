"""Draw the species cheat sheets (landscape pages, 2 x 3 cards) with reportlab.

Each card follows ``Mediterranean Fish Identification Guide example.png``: cyan header with a
snorkel-mask logo, the photograph, scientific and common names (EN/FR/IT), and a panel with
distinctive signs and habitat. The pictures are the reviewed *photographs* of the game, never
generated art (scientific identification needs real photos).
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib.colors import Color, white
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .card_data import ImageRow, PhotoCard, SpeciesInfo
from .card_render import CYAN, CYAN_DARK, RED, _fit_font_size, _latin1, credit_text
from .cheatsheet_text import SpeciesNotes

PAGE_SIZES: dict[str, tuple[float, float]] = {
    "a4": (841.89, 595.276),
    "letter": (792.0, 612.0),
}
COLUMNS, ROWS = 2, 3
MARGIN, GAP = 20.0, 10.0
NAVY = Color(0.05, 0.12, 0.45)
INK = Color(0.08, 0.1, 0.16)
PANEL = Color(0.93, 0.97, 1.0)
PHOTO_DPI = 300
BULLET = "•"


@dataclass
class SheetCard:
    species: SpeciesInfo
    notes: SpeciesNotes
    photos: list[ImageRow]  # one photo, or two (variant species) shown side by side
    labels: list[str]  # caption chip per photo ("" for none)


def card_size(page: tuple[float, float]) -> tuple[float, float]:
    width = (page[0] - 2 * MARGIN - (COLUMNS - 1) * GAP) / COLUMNS
    height = (page[1] - 2 * MARGIN - (ROWS - 1) * GAP) / ROWS
    return width, height


def slot_origin(page: tuple[float, float], index: int) -> tuple[float, float]:
    row, column = divmod(index, COLUMNS)
    width, height = card_size(page)
    return (MARGIN + column * (width + GAP),
            page[1] - MARGIN - (row + 1) * height - row * GAP)


def _crop_photo(path: Path, aspect: float, width_pt: float) -> ImageReader:
    """Fit the whole photo into a ``aspect`` (width / height) frame, over a blurred copy.

    Nothing is cropped away (the fish stays complete); the bars left and right are filled with a
    blurred enlargement of the same photograph. Downsampled to print resolution.
    """
    with Image.open(path) as source:
        image = source.convert("RGB")
    pixels = int(width_pt / 72 * PHOTO_DPI)
    frame = (pixels, int(pixels / aspect))
    ratio = image.width / image.height
    if abs(ratio - aspect) < 0.02:
        canvas_image = image.resize(frame, Image.LANCZOS)
    else:
        # cover-crop + blur as background
        if ratio > aspect:
            cover_w = int(image.height * aspect)
            left = (image.width - cover_w) // 2
            cover = image.crop((left, 0, left + cover_w, image.height))
        else:
            cover_h = int(image.width / aspect)
            top = (image.height - cover_h) // 2
            cover = image.crop((0, top, image.width, top + cover_h))
        canvas_image = cover.resize((frame[0] // 4, frame[1] // 4), Image.LANCZOS)
        blurred = canvas_image.filter(ImageFilter.GaussianBlur(3))
        canvas_image = blurred.resize(frame, Image.BILINEAR)
        scale = min(frame[0] / image.width, frame[1] / image.height)
        fitted = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)
        offset = ((frame[0] - fitted.width) // 2, (frame[1] - fitted.height) // 2)
        canvas_image.paste(fitted, offset)
    buffer = io.BytesIO()
    canvas_image.save(buffer, "JPEG", quality=88)
    buffer.seek(0)
    return ImageReader(buffer)


def _rounded_clip(canvas: Canvas, x: float, y: float, w: float, h: float, r: float) -> None:
    path = canvas.beginPath()
    path.roundRect(x, y, w, h, r)
    canvas.clipPath(path, stroke=0, fill=0)


def draw_mask_logo(canvas: Canvas, x: float, y: float, size: float) -> None:
    """Small white snorkel mask with a snorkel tube (vector), lower-left at (x, y)."""
    canvas.saveState()
    canvas.setStrokeColor(white)
    canvas.setFillColor(white)
    canvas.setLineWidth(size * 0.09)
    canvas.setLineCap(1)
    canvas.roundRect(x, y, size * 0.95, size * 0.62, size * 0.2, stroke=1, fill=0)
    canvas.circle(x + size * 0.3, y + size * 0.31, size * 0.12, stroke=0, fill=1)
    canvas.circle(x + size * 0.65, y + size * 0.31, size * 0.12, stroke=0, fill=1)
    tube = canvas.beginPath()
    tube.moveTo(x + size * 0.85, y + size * 0.55)
    tube.lineTo(x + size * 1.05, y + size * 1.0)
    canvas.drawPath(tube, stroke=1, fill=0)
    canvas.restoreState()


def _magnifier(canvas: Canvas, x: float, y: float, size: float) -> None:
    canvas.saveState()
    canvas.setFillColor(CYAN_DARK)
    canvas.circle(x + size / 2, y + size / 2, size / 2, stroke=0, fill=1)
    canvas.setStrokeColor(white)
    canvas.setFillColor(white)
    canvas.setLineWidth(size * 0.1)
    canvas.circle(x + size * 0.46, y + size * 0.54, size * 0.2, stroke=1, fill=0)
    canvas.setLineCap(1)
    canvas.line(x + size * 0.6, y + size * 0.4, x + size * 0.78, y + size * 0.22)
    canvas.restoreState()


def _wave(canvas: Canvas, x: float, y: float, size: float) -> None:
    """Little coral-ish icon for the habitat heading: three rounded blobs on a base."""
    canvas.saveState()
    canvas.setFillColor(CYAN_DARK)
    canvas.circle(x + size / 2, y + size / 2, size / 2, stroke=0, fill=1)
    canvas.setStrokeColor(white)
    canvas.setLineWidth(size * 0.09)
    canvas.setLineCap(1)
    for dx, top in ((0.3, 0.72), (0.5, 0.8), (0.7, 0.68)):
        canvas.line(x + size * dx, y + size * 0.25, x + size * dx, y + size * top)
    canvas.restoreState()


def draw_plate_icon(canvas: Canvas, x: float, y: float, size: float) -> None:
    """Plate with fork and knife (vector), lower-left corner at (x, y): "commonly eaten"."""
    canvas.saveState()
    centre_x, centre_y, radius = x + size / 2, y + size / 2, size * 0.3
    canvas.setStrokeColor(CYAN_DARK)
    canvas.setFillColor(white)
    canvas.setLineWidth(size * 0.07)
    canvas.setLineCap(1)
    canvas.circle(centre_x, centre_y, radius, stroke=1, fill=1)
    canvas.setLineWidth(size * 0.04)
    canvas.circle(centre_x, centre_y, radius * 0.62, stroke=1, fill=0)
    canvas.setLineWidth(size * 0.06)
    left, right = x + size * 0.07, x + size * 0.93
    canvas.line(left, y + size * 0.15, left, y + size * 0.85)  # fork handle + prongs
    for dx in (-0.045, 0.045):
        canvas.line(left + size * dx, y + size * 0.6, left + size * dx, y + size * 0.85)
    canvas.line(right, y + size * 0.15, right, y + size * 0.85)  # knife
    blade = canvas.beginPath()
    blade.moveTo(right, y + size * 0.85)
    blade.curveTo(right + size * 0.1, y + size * 0.8, right + size * 0.1, y + size * 0.55,
                  right, y + size * 0.5)
    canvas.drawPath(blade, stroke=1, fill=0)
    canvas.restoreState()


def _chip(canvas: Canvas, x: float, y: float, text: str, size: float = 6.5) -> None:
    text = _latin1(text)
    width = stringWidth(text, "Helvetica-Bold", size) + 8
    canvas.saveState()
    canvas.setFillColor(Color(1, 1, 1, 0.9))
    canvas.setStrokeColor(CYAN)
    canvas.setLineWidth(0.6)
    canvas.roundRect(x, y, width, size + 4.5, 3, stroke=1, fill=1)
    canvas.setFillColor(CYAN_DARK)
    canvas.setFont("Helvetica-Bold", size)
    canvas.drawString(x + 4, y + 2.6, text)
    canvas.restoreState()


def _habitat_line(species: SpeciesInfo) -> str:
    primary = species.primary
    parts = [f"Main: {primary.name_en}"] if primary else []
    others = [h.name_en for h in species.others]
    if others:
        parts.append("also " + ", ".join(others))
    return "; ".join(parts)


def _layout_panel(
    card: SheetCard, width: float, height: float
) -> tuple[float, list[tuple[str, str, bool]]]:
    """Choose the largest font size (9 -> 5.5 pt) at which all panel text fits ``height``."""
    notes = card.notes
    habitat_bullets = [_habitat_line(card.species), notes.habitat,
                       f"Depth {notes.depth}  |  Size {notes.size}"]
    habitat_bullets = [re.sub(r"(?<=\d)-(?=\d)", "–", b) for b in habitat_bullets]
    signs = [re.sub(r"(?<=\d)-(?=\d)", "–", b) for b in notes.signs]
    sections = [("Distinctive signs", signs), ("Habitat", habitat_bullets)]
    size = 9.0
    while True:
        lead = size * 1.18
        rows: list[tuple[str, str, bool]] = []
        total = 0.0
        for index, (title, bullets) in enumerate(sections):
            if index:
                total += 3
            total += 15  # heading
            rows.append(("heading", title, False))
            for bullet in bullets:
                lines = simpleSplit(_latin1(bullet), "Helvetica", size, width - 12)
                for number, line in enumerate(lines):
                    rows.append(("text", line, number == 0))
                total += lead * len(lines) + 1.5
        if notes.caution:
            lines = simpleSplit(_latin1(notes.caution), "Helvetica-Bold", size, width - 12)
            rows.extend(("caution", line, False) for line in lines)
            total += 3 + lead * len(lines)
        if total <= height or size <= 5.5:
            return size, rows
        size -= 0.25


def draw_card(
    canvas: Canvas, x: float, y: float, width: float, height: float, card: SheetCard
) -> None:
    species = card.species
    canvas.saveState()
    # Card body: soft water gradient, cyan border.
    _rounded_clip(canvas, x, y, width, height, 12)
    canvas.setFillColor(Color(0.9, 0.96, 0.99))
    canvas.rect(x, y, width, height, stroke=0, fill=1)
    canvas.setFillColor(Color(0.82, 0.93, 0.98))
    canvas.rect(x, y, width, height * 0.35, stroke=0, fill=1)

    # Header band (left 62 %), rounded on the right.
    band_h = 26.0
    canvas.setFillColor(CYAN)
    canvas.roundRect(x - 14, y + height - band_h, width * 0.58 + 14, band_h + 14, 14,
                     stroke=0, fill=1)
    draw_mask_logo(canvas, x + 11, y + height - band_h + 7, 14)
    canvas.setFillColor(white)
    canvas.setFont("Helvetica-Bold", 11.5)
    canvas.drawString(x + 34, y + height - band_h + 8.5, "MEDITERRANEAN FISH")

    # Photo(s).
    left_w = 168.0
    photo_h = 94.0
    photo_x, photo_y = x + 9, y + height - band_h - 5 - photo_h
    # One photo, or two equal halves side by side for sex / age variants (male + female,
    # adult + juvenile), each with its label chip.
    count = min(len(card.photos), 2)
    gap = 3.0
    frame_w = left_w if count < 2 else (left_w - gap) / 2
    for index in range(max(count, 1)):
        frame_x = photo_x + index * (frame_w + gap)
        canvas.saveState()
        _rounded_clip(canvas, frame_x, photo_y, frame_w, photo_h, 6)
        if card.photos:
            canvas.drawImage(_crop_photo(card.photos[index].path, frame_w / photo_h, frame_w),
                             frame_x, photo_y, frame_w, photo_h)
        else:
            canvas.setFillColor(Color(0.8, 0.85, 0.88))
            canvas.rect(frame_x, photo_y, frame_w, photo_h, stroke=0, fill=1)
            canvas.setFillColor(Color(0.35, 0.4, 0.45))
            canvas.setFont("Helvetica", 7)
            canvas.drawCentredString(frame_x + frame_w / 2, photo_y + photo_h / 2,
                                     "no approved photo")
        canvas.restoreState()
        canvas.setStrokeColor(white)
        canvas.setLineWidth(1.2)
        canvas.roundRect(frame_x, photo_y, frame_w, photo_h, 6, stroke=1, fill=0)
        if index < len(card.labels) and card.labels[index]:
            _chip(canvas, frame_x + 4, photo_y + photo_h - 14, card.labels[index])

    # Names.
    centre = photo_x + left_w / 2
    title = _latin1(species.scientific_name)
    title_size = _fit_font_size(title, "Helvetica-BoldOblique", 13, left_w)
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-BoldOblique", title_size)
    baseline = photo_y - 14
    canvas.drawCentredString(centre, baseline, title)
    for index, (code, value) in enumerate(
        (("EN", species.name_en), ("FR", species.name_fr), ("IT", species.name_it))
    ):
        row_y = baseline - 12 - index * 11
        canvas.setFillColor(CYAN_DARK)
        canvas.roundRect(photo_x, row_y - 2, 14, 9, 2, stroke=0, fill=1)
        canvas.setFillColor(white)
        canvas.setFont("Helvetica-Bold", 5.8)
        canvas.drawCentredString(photo_x + 7, row_y + 0.6, code)
        text = _latin1(value)
        size = _fit_font_size(text, "Helvetica", 8.5, left_w - 20, minimum=5.5)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica", size)
        canvas.drawString(photo_x + 19, row_y, text)

    # Right panel: distinctive signs + habitat.
    panel_x = x + left_w + 18
    panel_w = x + width - 8 - panel_x
    panel_y, panel_top = y + 8, y + height - 8
    canvas.setFillColor(Color(1, 1, 1, 0.96))
    canvas.setStrokeColor(Color(0.6, 0.82, 0.92))
    canvas.setLineWidth(0.6)
    canvas.roundRect(panel_x, panel_y, panel_w, panel_top - panel_y, 9, stroke=1, fill=1)
    size, rows = _layout_panel(card, panel_w, panel_top - panel_y - 10)
    lead = size * 1.18
    cursor = panel_top - 6
    first_heading = True
    for kind, text, bullet in rows:
        if kind == "heading":
            if not first_heading:
                cursor -= 3
            cursor -= 13
            (_magnifier if first_heading else _wave)(canvas, panel_x + 6, cursor - 2, 12)
            canvas.setFillColor(NAVY)
            canvas.setFont("Helvetica-Bold", 10)
            canvas.drawString(panel_x + 22, cursor + 0.5, text)
            if first_heading and card.notes.eaten:
                draw_plate_icon(canvas, panel_x + panel_w - 20, cursor - 4, 16)
            cursor -= 2
            first_heading = False
            continue
        cursor -= lead + (1.5 if bullet else 0)
        canvas.setFont("Helvetica-Bold" if kind == "caution" else "Helvetica", size)
        canvas.setFillColor(RED if kind == "caution" else INK)
        if bullet:
            canvas.drawString(panel_x + 7, cursor, BULLET)
        canvas.drawString(panel_x + (7 if kind == "caution" else 14), cursor, text)
    canvas.restoreState()

    canvas.saveState()
    canvas.setStrokeColor(CYAN)
    canvas.setLineWidth(1.6)
    canvas.roundRect(x + 0.8, y + 0.8, width - 1.6, height - 1.6, 11, stroke=1, fill=0)
    canvas.restoreState()


def build_cheatsheet_pdf(
    path: Path,
    cards: list[SheetCard],
    credits: list[str],
    page: tuple[float, float],
    on_page: Callable[[int, int], None] | None = None,
) -> int:
    """Write the cheat-sheet PDF (cards, then a photo-credit page); return the page count."""
    path.parent.mkdir(parents=True, exist_ok=True)
    per_page = COLUMNS * ROWS
    card_w, card_h = card_size(page)
    pages = -(-len(cards) // per_page)
    canvas = Canvas(str(path), pagesize=page)
    canvas.setTitle("Mediterranean Fish - Identification cheat sheets")
    canvas.setAuthor("Fishfinder")
    for number in range(pages):
        for offset, card in enumerate(cards[number * per_page : (number + 1) * per_page]):
            x, y = slot_origin(page, offset)
            draw_card(canvas, x, y, card_w, card_h, card)
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(Color(0.4, 0.4, 0.4))
        canvas.drawCentredString(
            page[0] / 2, 8,
            f"Mediterranean Fish - identification cheat sheets - page {number + 1}/{pages}"
            " - plate icon = commonly eaten - study aid: do not show during the game",
        )
        canvas.showPage()
        if on_page:
            on_page(number + 1, pages)
    _draw_credits(canvas, credits, page)
    canvas.showPage()
    canvas.save()
    return pages + 1


def _draw_credits(canvas: Canvas, credits: list[str], page: tuple[float, float]) -> None:
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 14)
    canvas.drawString(MARGIN + 10, page[1] - MARGIN - 14, "Photo credits")
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(INK)
    canvas.drawString(
        MARGIN + 10, page[1] - MARGIN - 28,
        "Photographs for personal, non-commercial use only; check each licence before other use.",
    )
    per_column = -(-len(credits) // 2)
    column_w = (page[0] - 2 * MARGIN - 20) / 2
    for index, line in enumerate(credits):
        column, row = divmod(index, per_column)
        cx = MARGIN + 10 + column * column_w
        cy = page[1] - MARGIN - 46 - row * 10.5
        canvas.setFont("Helvetica", 6.4)
        text = _latin1(line)
        if stringWidth(text, "Helvetica", 6.4) > column_w - 8:
            while stringWidth(text + "...", "Helvetica", 6.4) > column_w - 8:
                text = text[:-1]
            text = text.rstrip() + "..."
        canvas.drawString(cx, cy, text)


def credit_line(species: SpeciesInfo, image: ImageRow, label: str = "") -> str:
    """One credits-page line: species, optional variant label, photographer, licence, source."""
    text = credit_text(PhotoCard(species=species, image=image, number=1))
    prefix = species.scientific_name + (f" ({label})" if label else "")
    return f"{prefix}: {text}"
