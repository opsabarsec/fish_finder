"""Print geometry for card sheets, measured from ``fish_game/images/printout.jpg``.

The template is a US Letter page (612 x 792 pt) with 2 columns x 4 rows of rounded
placeholders. Measured outlines: each placeholder is 243 x 167.5 pt (85.7 x 59.1 mm), with
27 pt between columns and 12 pt between rows. The grid is centred on the page so the sheet
is symmetric, which is what makes duplex back pages line up with their fronts.

Duplex rule (long-edge flip, portrait): the back of the card in column 0 prints in the
last column of the back sheet, and vice versa. ``slot_origin(..., back=True)`` does that.
"""

from __future__ import annotations

from dataclasses import dataclass

CARD_WIDTH = 243.0
CARD_HEIGHT = 167.5
GAP_X = 27.0
GAP_Y = 12.0
COLUMNS = 2
ROWS = 4
CORNER_RADIUS = 8.0
CARDS_PER_SHEET = COLUMNS * ROWS

PAGE_SIZES: dict[str, tuple[float, float]] = {
    "letter": (612.0, 792.0),
    "a4": (595.276, 841.89),
}


@dataclass(frozen=True)
class Slot:
    """Lower-left corner of one card placeholder and which grid cell it is."""

    x: float
    y: float
    column: int
    row: int


def grid_size() -> tuple[float, float]:
    width = COLUMNS * CARD_WIDTH + (COLUMNS - 1) * GAP_X
    height = ROWS * CARD_HEIGHT + (ROWS - 1) * GAP_Y
    return width, height


def margins(page: tuple[float, float]) -> tuple[float, float]:
    """(horizontal, vertical) margin between page edge and the card grid."""
    width, height = grid_size()
    return (page[0] - width) / 2, (page[1] - height) / 2


def slot_origin(page: tuple[float, float], index: int, back: bool = False) -> Slot:
    """Position of card ``index`` (0-7, reading order from the top-left) on a sheet.

    With ``back=True`` the column is mirrored for long-edge duplex printing.
    """
    if not 0 <= index < CARDS_PER_SHEET:
        raise ValueError(f"slot index out of range: {index}")
    row, column = divmod(index, COLUMNS)
    if back:
        column = COLUMNS - 1 - column
    margin_x, margin_y = margins(page)
    x = margin_x + column * (CARD_WIDTH + GAP_X)
    # PDF origin is bottom-left, rows count from the top.
    y = page[1] - margin_y - (row + 1) * CARD_HEIGHT - row * GAP_Y
    return Slot(x=x, y=y, column=column, row=row)


def outer_side(slot: Slot) -> str:
    """Which page margin a card sits next to: 'left' or 'right'."""
    return "left" if slot.column == 0 else "right"
