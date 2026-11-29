"""Draw card sheets into PDF files with reportlab.

Sheets alternate front, back, front, back ...: odd PDF pages are fronts, even pages are the
matching backs with the columns mirrored for long-edge duplex printing.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color, white
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .card_art import SCENES
from .card_data import HabitatCard, PhotoCard, SpeciesInfo, qr_payload
from .card_layout import (
    CARD_HEIGHT,
    CARD_WIDTH,
    CARDS_PER_SHEET,
    CORNER_RADIUS,
    Slot,
    outer_side,
    slot_origin,
)

CYAN = Color(0 / 255, 154 / 255, 189 / 255)
CYAN_DARK = Color(0 / 255, 95 / 255, 124 / 255)
GREY = Color(0.45, 0.45, 0.45)
RED = Color(0.75, 0.1, 0.1)
QR_SIZE = 60.0  # pt (about 21 mm); sits in the empty lower-right corner of the back template
QR_MARGIN = 9.0
PHOTO_DPI = 300
BULLET = "•"  # in the built-in fonts (cp1252), unlike the filled circle


@dataclass
class DrawOptions:
    cut_lines: bool = True
    credit: bool = True


@dataclass
class Face:
    """Everything needed to print one side of one card."""

    draw: Callable[[Canvas, float, float], None]  # draws the card at (x, y), size = CARD size
    label: str  # first margin line (latin name)
    note: str  # second margin line, e.g. "photo 2/3"
    warning: str = ""  # third margin line, e.g. "DRAFT"


@dataclass
class CardPair:
    front: Face
    back: Face


# --- helpers ------------------------------------------------------------------------------

def _latin1(text: str) -> str:
    """Built-in PDF fonts cover Latin-1; replace anything else instead of crashing."""
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _fit_font_size(
    text: str, font: str, size: float, max_width: float, minimum: float = 5.0
) -> float:
    while size > minimum and stringWidth(text, font, size) > max_width:
        size -= 0.25
    return size


def _rounded_clip(canvas: Canvas, x: float, y: float) -> None:
    path = canvas.beginPath()
    path.roundRect(x, y, CARD_WIDTH, CARD_HEIGHT, CORNER_RADIUS)
    canvas.clipPath(path, stroke=0, fill=0)


def _draw_cut_outline(canvas: Canvas, x: float, y: float) -> None:
    canvas.saveState()
    canvas.setStrokeColor(Color(0.55, 0.55, 0.55))
    canvas.setLineWidth(0.3)
    canvas.roundRect(x, y, CARD_WIDTH, CARD_HEIGHT, CORNER_RADIUS, stroke=1, fill=0)
    canvas.restoreState()


def _cyan_bbox(image: Image.Image) -> tuple[int, int, int, int]:
    """Bounding box of the cyan card area inside the template PNG (it has a white margin)."""
    rgb = image.convert("RGB")
    small = rgb.resize((rgb.width // 4, rgb.height // 4))
    xs: list[int] = []
    ys: list[int] = []
    for y in range(small.height):
        for x in range(small.width):
            r, g, b = small.getpixel((x, y))
            if r < 80 and g > 110 and b > 150:
                xs.append(x)
                ys.append(y)
    if not xs:
        raise ValueError("template has no cyan area; is this the card back template?")
    return min(xs) * 4, min(ys) * 4, (max(xs) + 1) * 4, (max(ys) + 1) * 4


def load_back_template(path: Path) -> tuple[ImageReader, Color]:
    """Crop the template to its cyan area (inset to avoid its rounded corners)."""
    with Image.open(path) as source:
        left, top, right, bottom = _cyan_bbox(source)
        inset = int(0.02 * (right - left))
        box = (left + inset, top + inset, right - inset, bottom - inset)
        cropped = source.convert("RGB").crop(box)
    red, green, blue = cropped.getpixel((4, 4))
    buffer = io.BytesIO()
    cropped.save(buffer, "PNG")
    buffer.seek(0)
    return ImageReader(buffer), Color(red / 255, green / 255, blue / 255)


def prepare_photo(path: Path) -> ImageReader:
    """Center-crop to the card's aspect ratio and downsample to print resolution."""
    with Image.open(path) as source:
        image = source.convert("RGB")
    target = CARD_WIDTH / CARD_HEIGHT
    ratio = image.width / image.height
    if ratio > target:
        new_width = int(image.height * target)
        left = (image.width - new_width) // 2
        image = image.crop((left, 0, left + new_width, image.height))
    else:
        new_height = int(image.width / target)
        top = (image.height - new_height) // 2
        image = image.crop((0, top, image.width, top + new_height))
    pixels = int(CARD_WIDTH / 72 * PHOTO_DPI)
    if image.width > pixels:
        image = image.resize((pixels, int(pixels / target)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=88)
    buffer.seek(0)
    return ImageReader(buffer)


def credit_text(card: PhotoCard) -> str:
    image = card.image
    name = re.sub(r"^\(c\)\s*", "", image.photographer.strip(), flags=re.IGNORECASE)
    name = re.sub(r",?\s*some rights reserved.*$", "", name, flags=re.IGNORECASE).strip()
    if not re.search(r"\w", name):  # e.g. "???????" from a mis-encoded Commons author
        name = ""
    parts = [f"© {name}" if name else "", image.licence, image.source_name]
    return " · ".join(part for part in parts if part)


# --- card faces ---------------------------------------------------------------------------

def draw_qr(canvas: Canvas, payload: str, x: float, y: float, size: float) -> None:
    """White patch plus vector QR (patch = QR quiet zone, so the code scans on cyan)."""
    widget = QrCodeWidget(payload, barLevel="L", barBorder=3)
    left, bottom, right, top = widget.getBounds()
    scale_x, scale_y = size / (right - left), size / (top - bottom)
    drawing = Drawing(size, size, transform=[scale_x, 0, 0, scale_y, 0, 0])
    drawing.add(widget)
    canvas.saveState()
    canvas.setFillColor(white)
    canvas.roundRect(x, y, size, size, 3, stroke=0, fill=1)
    canvas.restoreState()
    renderPDF.draw(drawing, canvas, x, y)


def photo_front(card: PhotoCard, options: DrawOptions) -> Callable[[Canvas, float, float], None]:
    def draw(canvas: Canvas, x: float, y: float) -> None:
        canvas.saveState()
        _rounded_clip(canvas, x, y)
        canvas.drawImage(prepare_photo(card.image.path), x, y, CARD_WIDTH, CARD_HEIGHT)
        if options.credit:
            text = _latin1(credit_text(card))
            size = _fit_font_size(text, "Helvetica", 5.0, CARD_WIDTH - 10, minimum=3.5)
            canvas.setFillColor(Color(0, 0, 0, alpha=0.55))
            canvas.rect(x, y, CARD_WIDTH, 9, stroke=0, fill=1)
            canvas.setFillColor(white)
            canvas.setFont("Helvetica", size)
            canvas.drawString(x + 5, y + 3, text)
        canvas.restoreState()

    return draw


def photo_back(
    card: PhotoCard, template: tuple[ImageReader, Color]
) -> Callable[[Canvas, float, float], None]:
    image, background = template
    payload = qr_payload(card.species)

    def draw(canvas: Canvas, x: float, y: float) -> None:
        _draw_template(canvas, image, background, x, y)
        draw_qr(canvas, payload, x + CARD_WIDTH - QR_SIZE - QR_MARGIN, y + QR_MARGIN, QR_SIZE)

    return draw


def _draw_template(
    canvas: Canvas, image: ImageReader, background: Color, x: float, y: float
) -> None:
    canvas.saveState()
    _rounded_clip(canvas, x, y)
    canvas.setFillColor(background)
    canvas.rect(x, y, CARD_WIDTH, CARD_HEIGHT, stroke=0, fill=1)
    width, height = image.getSize()
    scaled_height = CARD_WIDTH * height / width  # fit to width, cyan fill above/below
    canvas.drawImage(image, x, y + (CARD_HEIGHT - scaled_height) / 2, CARD_WIDTH, scaled_height)
    canvas.restoreState()


def plain_back(template: tuple[ImageReader, Color]) -> Callable[[Canvas, float, float], None]:
    image, background = template

    def draw(canvas: Canvas, x: float, y: float) -> None:
        _draw_template(canvas, image, background, x, y)

    return draw


def name_front(species: SpeciesInfo) -> Callable[[Canvas, float, float], None]:
    """Name card: latin name large, then English, Francais, Italiano. No habitat on purpose.

    The habitat is a second guess for the players: it lives only on the (hidden) back of the
    environment cards and in the photo-card QR code.
    """

    def draw(canvas: Canvas, x: float, y: float) -> None:
        canvas.saveState()
        _rounded_clip(canvas, x, y)
        canvas.setFillColor(white)
        canvas.rect(x, y, CARD_WIDTH, CARD_HEIGHT, stroke=0, fill=1)
        canvas.setStrokeColor(CYAN)
        canvas.setLineWidth(2)
        canvas.roundRect(
            x + 5, y + 5, CARD_WIDTH - 10, CARD_HEIGHT - 10, CORNER_RADIUS - 2, stroke=1, fill=0
        )

        title = _latin1(species.scientific_name)
        size = _fit_font_size(title, "Helvetica-BoldOblique", 22, CARD_WIDTH - 36)
        canvas.setFillColor(CYAN_DARK)
        canvas.setFont("Helvetica-BoldOblique", size)
        canvas.drawCentredString(x + CARD_WIDTH / 2, y + CARD_HEIGHT - 58, title)
        canvas.setStrokeColor(CYAN)
        canvas.setLineWidth(0.8)
        canvas.line(x + 28, y + CARD_HEIGHT - 72, x + CARD_WIDTH - 28, y + CARD_HEIGHT - 72)

        names = (("EN", species.name_en), ("FR", species.name_fr), ("IT", species.name_it))
        for index, (code, value) in enumerate(names):
            baseline = y + CARD_HEIGHT - 94 - index * 20
            text = _latin1(value)
            font_size = _fit_font_size(text, "Helvetica", 13, CARD_WIDTH - 90)
            canvas.setFillColor(CYAN)
            canvas.setFont("Helvetica-Bold", 7.5)
            canvas.drawString(x + 24, baseline, code)
            canvas.setFillColor(Color(0.1, 0.1, 0.1))
            canvas.setFont("Helvetica", font_size)
            canvas.drawString(x + 44, baseline, text)
        canvas.restoreState()

    return draw


def habitat_front(card: HabitatCard) -> Callable[[Canvas, float, float], None]:
    """Environment card front: illustration, name, and the habitat points."""

    def draw(canvas: Canvas, x: float, y: float) -> None:
        canvas.saveState()
        _rounded_clip(canvas, x, y)
        SCENES[card.code](canvas, x, y, CARD_WIDTH, CARD_HEIGHT)
        canvas.setFillColor(Color(0, 0, 0, alpha=0.45))
        canvas.rect(x, y + CARD_HEIGHT - 44, CARD_WIDTH, 44, stroke=0, fill=1)
        canvas.setFillColor(white)
        title = _latin1(card.name_it.upper())
        size = _fit_font_size(title, "Helvetica-Bold", 17, CARD_WIDTH - 90)
        canvas.setFont("Helvetica-Bold", size)
        canvas.drawString(x + 12, y + CARD_HEIGHT - 24, title)
        canvas.setFont("Helvetica", 9)
        canvas.drawString(x + 12, y + CARD_HEIGHT - 37, _latin1(card.name_en))
        canvas.setFillColor(white)
        canvas.roundRect(x + CARD_WIDTH - 62, y + CARD_HEIGHT - 39, 50, 30, 6, stroke=0, fill=1)
        canvas.setFillColor(CYAN_DARK)
        canvas.setFont("Helvetica-Bold", 7)
        canvas.drawCentredString(x + CARD_WIDTH - 37, y + CARD_HEIGHT - 20, "HABITAT")
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawCentredString(x + CARD_WIDTH - 37, y + CARD_HEIGHT - 34, f"{card.points} pt")
        canvas.setFillColor(Color(0, 0, 0, alpha=0.45))
        canvas.rect(x, y, CARD_WIDTH, 15, stroke=0, fill=1)
        canvas.setFillColor(white)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(x + 8, y + 5, _latin1(card.description))
        canvas.restoreState()

    return draw


def _list_layout(names: list[str]) -> tuple[int, float, float]:
    """(columns, font size, line height) so every name fits in the list area."""
    area_width, area_height = CARD_WIDTH - 28, 100.0
    for columns in (1, 2, 3):
        for size in (8.5, 8.0, 7.5, 7.0, 6.5, 6.0, 5.6):
            widest = max(stringWidth("o " + name, "Helvetica-BoldOblique", size) for name in names)
            rows = -(-len(names) // columns)
            if widest <= area_width / columns - 4 and rows * (size + 2.0) <= area_height:
                return columns, size, size + 2.0
    return 3, 5.2, 7.0


def habitat_back(card: HabitatCard) -> Callable[[Canvas, float, float], None]:
    """Environment card back: the species associated with this habitat (kept hidden in play)."""

    def draw(canvas: Canvas, x: float, y: float) -> None:
        canvas.saveState()
        _rounded_clip(canvas, x, y)
        canvas.setFillColor(white)
        canvas.rect(x, y, CARD_WIDTH, CARD_HEIGHT, stroke=0, fill=1)
        canvas.setStrokeColor(CYAN)
        canvas.setLineWidth(2)
        canvas.roundRect(
            x + 5, y + 5, CARD_WIDTH - 10, CARD_HEIGHT - 10, CORNER_RADIUS - 2, stroke=1, fill=0
        )
        canvas.setFillColor(CYAN_DARK)
        heading = _latin1(f"{card.name_it} / {card.name_en}")
        size = _fit_font_size(heading, "Helvetica-Bold", 12, CARD_WIDTH - 28)
        canvas.setFont("Helvetica-Bold", size)
        canvas.drawString(x + 14, y + CARD_HEIGHT - 24, heading)
        canvas.setFillColor(CYAN)
        canvas.setFont("Helvetica-Bold", 6.5)
        canvas.drawString(x + 14, y + CARD_HEIGHT - 35, "SPECIES FOUND HERE")
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(GREY)
        canvas.drawRightString(
            x + CARD_WIDTH - 14, y + CARD_HEIGHT - 35,
            f"{BULLET} main habitat: {card.points} pt   o also valid: +1",
        )
        entries = [(name, True) for name in card.primary]
        entries += [(name, False) for name in card.secondary]
        names = [name for name, _ in entries]
        columns, size, line = _list_layout(names)
        rows = -(-len(entries) // columns)
        column_width = (CARD_WIDTH - 28) / columns
        top = y + CARD_HEIGHT - 48
        for index, (name, main) in enumerate(entries):
            column, row = divmod(index, rows)
            px = x + 14 + column * column_width
            py = top - row * line
            canvas.setFillColor(CYAN_DARK if main else Color(0.2, 0.2, 0.2))
            canvas.setFont("Helvetica-BoldOblique" if main else "Helvetica-Oblique", size)
            canvas.drawString(px, py, _latin1((BULLET if main else "o") + " " + name))
        canvas.restoreState()

    return draw


# --- sheet assembly -----------------------------------------------------------------------

def _draw_margin_label(canvas: Canvas, page: tuple[float, float], slot: Slot, face: Face) -> None:
    """Rotated text in the outer page margin beside the card (cut away after printing)."""
    margin_x = slot.x if outer_side(slot) == "left" else page[0] - (slot.x + CARD_WIDTH)
    centre_x = slot.x / 2 if outer_side(slot) == "left" else page[0] - margin_x / 2
    centre_y = slot.y + CARD_HEIGHT / 2
    canvas.saveState()
    canvas.translate(centre_x, centre_y)
    canvas.rotate(90 if outer_side(slot) == "left" else -90)
    lines = [
        (face.label, "Helvetica-BoldOblique", 8, Color(0.1, 0.1, 0.1)),
        (face.note, "Helvetica", 6.5, GREY),
    ]
    if face.warning:
        lines.append((face.warning, "Helvetica-Bold", 6, RED))
    offset = (len(lines) - 1) * 4.5
    for text, font, size, colour in lines:
        text = _latin1(text)
        size = _fit_font_size(text, font, size, CARD_HEIGHT - 10)
        canvas.setFillColor(colour)
        canvas.setFont(font, size)
        canvas.drawCentredString(0, offset - 2, text)
        offset -= 9
    canvas.restoreState()


def _draw_sheet(
    canvas: Canvas,
    page: tuple[float, float],
    pairs: list[CardPair],
    back: bool,
    title: str,
    sheet_number: int,
    sheet_count: int,
    options: DrawOptions,
) -> None:
    for index, pair in enumerate(pairs):
        slot = slot_origin(page, index, back=back)
        face = pair.back if back else pair.front
        face.draw(canvas, slot.x, slot.y)
        if options.cut_lines:
            _draw_cut_outline(canvas, slot.x, slot.y)
        _draw_margin_label(canvas, page, slot, face)
    side = "BACK" if back else "FRONT"
    canvas.setFillColor(GREY)
    canvas.setFont("Helvetica", 6)
    canvas.drawCentredString(
        page[0] / 2, page[1] - 14,
        f"{title} - sheet {sheet_number}/{sheet_count} - {side} - print duplex, flip on LONG edge, "
        "scale 100% (no fit to page)",
    )
    canvas.showPage()


def build_pdf(
    path: Path,
    title: str,
    pairs: list[CardPair],
    page: tuple[float, float],
    options: DrawOptions,
    on_sheet: Callable[[int, int], None] | None = None,
) -> int:
    """Write the PDF (front sheet, back sheet, ...) and return its page count."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".pdf.tmp")
    canvas = Canvas(str(temporary), pagesize=page)
    canvas.setTitle(title)
    sheets = [pairs[i : i + CARDS_PER_SHEET] for i in range(0, len(pairs), CARDS_PER_SHEET)]
    for number, sheet in enumerate(sheets, start=1):
        _draw_sheet(canvas, page, sheet, False, title, number, len(sheets), options)
        _draw_sheet(canvas, page, sheet, True, title, number, len(sheets), options)
        if on_sheet:
            on_sheet(number, len(sheets))
    pages = canvas.getPageNumber() - 1
    canvas.save()
    temporary.replace(path)
    return pages
