from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from src.helpers import card_layout as layout
from src.helpers.card_data import (
    Habitat,
    ImageRow,
    SpeciesInfo,
    qr_payload,
    select_for_species,
    select_photo_cards,
)
from src.helpers.card_render import (
    CardPair,
    DrawOptions,
    Face,
    build_pdf,
    credit_text,
    draw_qr,
)


def make_species(name="Sparus aurata", sid=1, variants=()):
    return SpeciesInfo(
        species_id=sid, scientific_name=name, name_it="Orata", name_en="Gilthead seabream",
        name_fr="Daurade royale",
        habitats=(
            Habitat("posidonia", "Posidonia meadows", "Praterie di Posidonia", "primary"),
            Habitat("rocks", "Rocky shores", "Rocce", "secondary"),
        ),
        variants=variants,
    )


def make_image(tmp_path, image_id, sid=1, status="pending", variant=None, photographer="A",
               size=(2000, 1500), flags="", slot=None):
    path = tmp_path / f"{image_id}.jpg"
    if not path.exists():
        Image.new("RGB", (60, 40), (10, 100, 160)).save(path)
    return ImageRow(image_id, sid, path, status, variant, slot, size[0], size[1], photographer,
                    "CC BY 4.0", "Wikimedia Commons", flags)


# --- layout ---------------------------------------------------------------------------------

@pytest.mark.parametrize("page", layout.PAGE_SIZES.values())
def test_slots_fit_page_and_do_not_overlap(page):
    slots = [layout.slot_origin(page, i) for i in range(layout.CARDS_PER_SHEET)]
    for slot in slots:
        assert slot.x >= 0 and slot.y >= 0
        assert slot.x + layout.CARD_WIDTH <= page[0] and slot.y + layout.CARD_HEIGHT <= page[1]
    assert len({(round(s.x), round(s.y)) for s in slots}) == layout.CARDS_PER_SHEET


def test_back_sheet_is_mirrored_for_long_edge_duplex():
    page = layout.PAGE_SIZES["letter"]
    for index in range(layout.CARDS_PER_SHEET):
        front = layout.slot_origin(page, index)
        back = layout.slot_origin(page, index, back=True)
        assert back.y == front.y and back.row == front.row
        # mirrored about the vertical centre line of the page
        assert front.x + back.x + layout.CARD_WIDTH == pytest.approx(page[0])


def test_letter_layout_matches_measured_template():
    # Measured from fish_game/images/printout.jpg (612 x 792 pt): first card ~x 45-288, y 36-203.
    slot = layout.slot_origin(layout.PAGE_SIZES["letter"], 0)
    assert slot.x == pytest.approx(49.5, abs=6)
    assert 792 - (slot.y + layout.CARD_HEIGHT) == pytest.approx(43, abs=8)
    assert layout.CARD_WIDTH == pytest.approx(243, abs=1)
    assert layout.CARD_HEIGHT == pytest.approx(167.5, abs=1)


# --- content ---------------------------------------------------------------------------------

def test_qr_payload_has_names_and_habitats_but_stays_short():
    payload = qr_payload(make_species())
    assert payload.splitlines()[0] == "Sparus aurata"
    assert "Orata" in payload and "Gilthead seabream" in payload and "Daurade royale" in payload
    assert "Posidonia meadows (main)" in payload and "Rocky shores" in payload
    assert len(payload) < 130


def test_selection_prefers_approved_and_never_uses_pending_by_default(tmp_path):
    species = make_species()
    images = [
        make_image(tmp_path, 1, status="approved", photographer="A"),
        make_image(tmp_path, 2, status="pending", size=(6000, 4000), photographer="B"),
    ]
    chosen, problems = select_for_species(species, images, include_pending=False, count=3)
    assert [i.image_id for i in chosen] == [1]
    assert any("only 1 of 3" in p for p in problems)

    chosen, _ = select_for_species(species, images, include_pending=True, count=3)
    assert chosen[0].image_id == 1 and {i.image_id for i in chosen} == {1, 2}


def test_selection_skips_rejected_and_missing_files(tmp_path):
    species = make_species()
    gone = make_image(tmp_path, 3)
    gone.path.unlink()
    images = [make_image(tmp_path, 1, status="rejected"), gone, make_image(tmp_path, 2)]
    chosen, _ = select_for_species(species, images, include_pending=True, count=3)
    assert [i.image_id for i in chosen] == [2]


def test_variant_species_get_one_photo_per_variant(tmp_path):
    species = make_species("Coris julis", variants=("male", "female"))
    images = [
        make_image(tmp_path, 1, variant="male", size=(6000, 4000), photographer="A"),
        make_image(tmp_path, 2, variant="male", size=(6000, 4000), photographer="B"),
        make_image(tmp_path, 3, variant="male", size=(6000, 4000), photographer="C"),
        make_image(tmp_path, 4, variant="female", size=(1300, 800), photographer="D"),
    ]
    chosen, problems = select_for_species(species, images, include_pending=True, count=3)
    assert 4 in {i.image_id for i in chosen}
    assert not problems


def test_missing_variant_is_reported(tmp_path):
    species = make_species("Coris julis", variants=("male", "female"))
    images = [make_image(tmp_path, 1, variant="male")]
    _, problems = select_for_species(species, images, include_pending=True, count=3)
    assert any("female" in p for p in problems)


def test_selection_numbers_cards_per_species(tmp_path):
    species_list = [make_species("A a", 1), make_species("B b", 2)]
    images = [make_image(tmp_path, i, sid=1 + i % 2, photographer=str(i)) for i in range(1, 9)]
    report = select_photo_cards(species_list, images, include_pending=True, count=3)
    assert [c.number for c in report.cards] == [1, 2, 3, 1, 2, 3]


def test_credit_text_cleans_inaturalist_attribution_and_bad_names(tmp_path):
    from src.helpers.card_data import PhotoCard

    species = make_species()
    inat = make_image(tmp_path, 1, photographer="(c) Jane Doe, some rights reserved (CC BY-NC)")
    assert credit_text(PhotoCard(species, inat, 1)).startswith("© Jane Doe ·")
    broken = make_image(tmp_path, 2, photographer="???????")
    assert "?" not in credit_text(PhotoCard(species, broken, 1))


# --- PDF -------------------------------------------------------------------------------------

def test_build_pdf_alternates_front_and_back_pages(tmp_path):
    drawn: list[str] = []

    def face(tag):
        return Face(lambda canvas, x, y: drawn.append(tag), "Sparus aurata", "note")

    pairs = [CardPair(face("F"), face("B")) for _ in range(11)]  # 2 sheets
    out = tmp_path / "deck.pdf"
    pages = build_pdf(out, "t", pairs, layout.PAGE_SIZES["a4"], DrawOptions())
    assert pages == 4 and out.stat().st_size > 0
    assert drawn[:8] == ["F"] * 8 and drawn[8:16] == ["B"] * 8  # fronts first, then backs
    assert not list(tmp_path.glob("*.tmp"))


def test_qr_drawing_does_not_raise(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    canvas = Canvas(str(tmp_path / "qr.pdf"))
    draw_qr(canvas, qr_payload(make_species()) + " éè", 10, 10, 60)
    canvas.save()
    assert Path(tmp_path / "qr.pdf").stat().st_size > 0


# --- environment cards ------------------------------------------------------------------------

def test_habitat_cards_come_from_the_database_with_rule_points():
    import sqlite3

    from src.helpers.card_data import HABITAT_POINTS, load_habitat_cards

    conn = sqlite3.connect("db/fishfinder.sqlite3")
    conn.row_factory = sqlite3.Row
    try:
        cards = load_habitat_cards(conn)
    finally:
        conn.close()
    assert [c.code for c in cards] == ["rocks", "posidonia", "sandy_bottoms", "open_water"]
    assert {c.code: c.points for c in cards} == HABITAT_POINTS == {
        "rocks": 1, "posidonia": 3, "sandy_bottoms": 2, "open_water": 2,
    }
    assert all(c.primary for c in cards)


def test_environment_cards_draw_and_fit_in_the_free_slots(tmp_path):
    from src.helpers.card_data import HabitatCard
    from src.helpers.card_render import _list_layout, habitat_back, habitat_front

    species = [f"Genus species{n}" for n in range(26)]
    card = HabitatCard("rocks", "Rocky shores", "Rocce", "Rocky reefs", 1,
                       tuple(species[:12]), tuple(species[12:]))
    columns, size, line = _list_layout(species)
    assert columns in (2, 3) and size >= 5.2
    pair = CardPair(Face(habitat_front(card), "Rocce", "front"),
                    Face(habitat_back(card), "Rocce", "back"))
    # 90 photo cards leave 6 free slots on the last sheet: 4 environment cards fit there
    pairs = [CardPair(Face(lambda c, x, y: None, "a", "n"), Face(lambda c, x, y: None, "a", "n"))
             for _ in range(90)] + [pair] * 4
    page = layout.PAGE_SIZES["letter"]
    assert build_pdf(tmp_path / "d.pdf", "t", pairs, page, DrawOptions()) == 24
