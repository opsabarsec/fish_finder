from __future__ import annotations

from PIL import Image

from src.fishfinder_species import load_species as load_master_species
from src.helpers.card_data import Habitat, ImageRow, SpeciesInfo
from src.helpers.cheatsheet_render import (
    PAGE_SIZES,
    SheetCard,
    build_cheatsheet_pdf,
    card_size,
    credit_line,
)
from src.helpers.cheatsheet_text import NOTES


def test_every_game_species_has_notes():
    names = {s.scientific_name for s in load_master_species()}
    assert len(names) == 30
    assert names == set(NOTES)
    for notes in NOTES.values():
        assert 3 <= len(notes.signs) <= 4 and notes.habitat and notes.depth and notes.size


def _species() -> SpeciesInfo:
    return SpeciesInfo(
        species_id=1, scientific_name="Sparus aurata", name_it="Orata",
        name_en="Gilthead seabream", name_fr="Daurade royale",
        habitats=(Habitat("posidonia", "Posidonia meadows", "Praterie", "primary"),),
    )


def _image(tmp_path, size=(1200, 800)) -> ImageRow:
    path = tmp_path / "fish.jpg"
    Image.new("RGB", size, (30, 120, 200)).save(path)
    return ImageRow(1, 1, path, "approved", None, "A", size[0], size[1], "(c) Jane", "CC BY 4.0",
                    "Wikimedia Commons", "")


def test_pdf_pages_and_missing_photo(tmp_path):
    species = _species()
    cards = [SheetCard(species, NOTES["Sparus aurata"], [_image(tmp_path)], [])] * 7
    cards.append(SheetCard(species, NOTES["Sparus aurata"], [], []))  # no photo: placeholder
    out = tmp_path / "out" / "sheets.pdf"
    pages = build_cheatsheet_pdf(out, cards, ["line"], PAGE_SIZES["a4"])
    assert pages == 3  # 8 cards -> 2 pages of 6, plus the credits page
    assert out.read_bytes().startswith(b"%PDF")


def test_card_size_fits_page_and_credit_line(tmp_path):
    width, height = card_size(PAGE_SIZES["a4"])
    assert 2 * width < PAGE_SIZES["a4"][0] and 3 * height < PAGE_SIZES["a4"][1]
    line = credit_line(_species(), _image(tmp_path), "Male")
    assert line.startswith("Sparus aurata (Male): ") and "Jane" in line


def test_plate_icon_marks_commonly_eaten_species_only():
    assert NOTES["Sparus aurata"].eaten and NOTES["Dicentrarchus labrax"].eaten
    assert not NOTES["Chromis chromis"].eaten and not NOTES["Muraena helena"].eaten
    assert 10 <= sum(n.eaten for n in NOTES.values()) < 30
